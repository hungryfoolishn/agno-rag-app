"""WeKnora 文档目录同步：幂等、分页、变更/停用/删除识别。

安全规则：列表调用失败或分页未完成时，不将未返回的文档视为删除。
"""
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.weknora_client import WeKnoraClient, WeKnoraError
from .config import SYNC_DROP_RATIO_GUARD
from .database import get_session
from .models import DiDocument, SyncState

logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _revision(doc: dict) -> str:
    return f"{doc.get('file_hash') or ''}:{doc.get('updated_at') or ''}"


async def sync_documents(client: WeKnoraClient, kb_ids: list[str] | None = None, session: Session | None = None) -> dict:
    """全量分页同步指定 KB（默认租户全部 KB）。幂等。"""
    own = session is None
    s = session or get_session()
    stats = {"scanned": 0, "created": 0, "updated": 0, "unchanged": 0,
             "missing_marked": 0, "errors": [], "kbs": []}
    try:
        if kb_ids:
            kbs = [{"id": kb} for kb in kb_ids]
        else:
            kbs = await client.list_knowledge_bases()
        known_before = s.execute(
            select(DiDocument).where(DiDocument.missing_since == "")).scalars().all()
        known_keys = {(d.knowledge_base_id, d.knowledge_id) for d in known_before}
        seen_keys: set = set()
        incomplete = False

        for kb in kbs:
            kb_id = kb["id"]
            try:
                docs = await client.list_knowledge(kb_id)
            except WeKnoraError as e:
                # 单 KB 失败：该 KB 文档不视为删除
                stats["errors"].append(f"kb {kb_id}: {e}")
                incomplete = True
                continue
            stats["kbs"].append({"kb_id": kb_id, "count": len(docs)})
            for doc in docs:
                stats["scanned"] += 1
                kid = doc.get("id") or ""
                if not kid:
                    continue
                seen_keys.add((kb_id, kid))
                rev = _revision(doc)
                row = s.execute(
                    select(DiDocument).where(
                        DiDocument.knowledge_base_id == kb_id,
                        DiDocument.knowledge_id == kid)).scalar_one_or_none()
                if row is None:
                    row = DiDocument(
                        knowledge_base_id=kb_id, knowledge_id=kid,
                        title=doc.get("title") or "", file_hash=doc.get("file_hash") or "",
                        source_updated_at=doc.get("updated_at") or "",
                        source_revision=rev, parse_status=doc.get("parse_status") or "",
                        enable_status=doc.get("enable_status") or "enabled",
                        file_type=doc.get("file_type") or "", last_seen_at=_now())
                    s.add(row)
                    stats["created"] += 1
                else:
                    changed = row.source_revision != rev or row.enable_status != (doc.get("enable_status") or "enabled")
                    row.title = doc.get("title") or row.title
                    row.file_hash = doc.get("file_hash") or row.file_hash
                    row.source_updated_at = doc.get("updated_at") or row.source_updated_at
                    row.source_revision = rev
                    row.parse_status = doc.get("parse_status") or row.parse_status
                    row.enable_status = doc.get("enable_status") or "enabled"
                    row.file_type = doc.get("file_type") or row.file_type
                    row.last_seen_at = _now()
                    if row.missing_since:
                        row.missing_since = ""  # 重新出现
                    if changed:
                        stats["updated"] += 1
                    else:
                        stats["unchanged"] += 1

        # 删除识别：仅在所有 KB 列表调用完整成功时执行；且数量突降超过阈值时保守跳过
        if not incomplete:
            missing = known_keys - seen_keys
            drop_ratio = (len(missing) / len(known_keys)) if known_keys else 0
            if known_keys and drop_ratio > SYNC_DROP_RATIO_GUARD:
                stats["errors"].append(
                    f"drop ratio {drop_ratio:.0%} exceeds guard {SYNC_DROP_RATIO_GUARD:.0%}; "
                    "missing docs NOT marked deleted")
            else:
                for d in known_before:
                    if (d.knowledge_base_id, d.knowledge_id) in missing:
                        d.missing_since = _now()
                        stats["missing_marked"] += 1

        st = s.get(SyncState, "singleton")
        if st is None:
            st = SyncState(id="singleton")
            s.add(st)
        st.last_sync_at = _now()
        st.stats = {k: v for k, v in stats.items()}
        s.commit()
        return stats
    except Exception:
        s.rollback()
        raise
    finally:
        if own:
            s.close()


def list_documents(session: Session, include_missing: bool = False) -> list[dict]:
    q = select(DiDocument)
    if not include_missing:
        q = q.where(DiDocument.missing_since == "")
    rows = session.execute(q.order_by(DiDocument.title)).scalars().all()
    return [
        {
            "document_id": r.id,
            "knowledge_base_id": r.knowledge_base_id,
            "knowledge_id": r.knowledge_id,
            "title": r.title,
            "parse_status": r.parse_status,
            "enable_status": r.enable_status,
            "file_type": r.file_type,
            "source_revision": r.source_revision,
            "missing_since": r.missing_since,
        }
        for r in rows
    ]
