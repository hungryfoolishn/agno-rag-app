"""版本发布：草稿 → 校验 → 发布（版本号递增+快照）→ 回滚；并发冲突检测。

发布语义：published_payload 才参与正式检索（Phase 5 只读它），草稿不影响。
"""
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from .contracts import DocumentProfile, ProfileStatus
from .models import DiProfile, DiProfileVersion
from .profile_service import _now

logger = logging.getLogger(__name__)


class PublishError(Exception):
    pass


def _validate_for_publish(s: Session, profile: DocumentProfile) -> list[str]:
    errors = []
    if not profile.summary or len(profile.summary.strip()) < 8:
        errors.append("摘要为空或过短")
    if not profile.keywords:
        errors.append("至少维护 1 个业务关键词")
    if profile.status not in (ProfileStatus.DRAFT, ProfileStatus.PUBLISHED, ProfileStatus.REVIEW_REQUIRED):
        errors.append(f"状态 {profile.status} 不允许发布")
    return errors


def publish(s: Session, document_id: str, base_updated_at: str | None, operator: str = "studio") -> dict:
    prof = s.execute(select(DiProfile).where(DiProfile.document_id == document_id)).scalar_one_or_none()
    if prof is None:
        raise LookupError("Profile 不存在")
    if base_updated_at and prof.draft_updated_at and prof.draft_updated_at != base_updated_at:
        raise PermissionError("CONFLICT: 配置已被他人修改，请刷新后重试")
    payload = dict(prof.payload or {})
    profile = DocumentProfile(**(payload | {"document_id": document_id}))
    errors = _validate_for_publish(s, profile)
    if errors:
        raise PublishError("; ".join(errors))

    new_no = (prof.version_no or 0) + 1
    ver = DiProfileVersion(document_id=document_id, version_no=new_no,
                           payload=prof.payload, status="PUBLISHED",
                           change_note=f"publish v{new_no}", created_by=operator,
                           created_at=_now())
    s.add(ver)
    s.flush()
    prof.published_version_id = ver.id
    prof.version_no = new_no
    prof.published_payload = prof.payload  # 生效快照
    prof.status = ProfileStatus.PUBLISHED.value
    prof.source_status = prof.source_status or "OK"
    prof.draft_updated_at = _now()
    prof.updated_at = prof.draft_updated_at
    s.commit()
    return {"document_id": document_id, "version_no": new_no, "version_id": ver.id}


def rollback(s: Session, document_id: str, target_version_no: int, operator: str = "studio") -> dict:
    """回滚：以历史版本内容发布为新版本（append-only，不删历史）。"""
    prof = s.execute(select(DiProfile).where(DiProfile.document_id == document_id)).scalar_one_or_none()
    if prof is None:
        raise LookupError("Profile 不存在")
    ver = s.execute(select(DiProfileVersion).where(
        DiProfileVersion.document_id == document_id,
        DiProfileVersion.version_no == target_version_no)).scalar_one_or_none()
    if ver is None:
        raise LookupError("目标版本不存在")
    if ver.status == "ROLLED_BACK":
        raise PublishError("目标版本已被回滚，不能再次回滚到它")
    new_no = (prof.version_no or 0) + 1
    restored = dict(ver.payload)
    new_ver = DiProfileVersion(document_id=document_id, version_no=new_no,
                               payload=restored, status="PUBLISHED",
                               change_note=f"rollback to v{target_version_no}",
                               created_by=operator, created_at=_now())
    s.add(new_ver)
    s.flush()
    ver.status = "ROLLED_BACK" if ver.status == "PUBLISHED" else ver.status
    prof.published_version_id = new_ver.id
    prof.version_no = new_no
    prof.published_payload = restored
    prof.payload = restored  # 草稿同步为回滚内容
    prof.status = ProfileStatus.PUBLISHED.value
    prof.draft_updated_at = _now()
    s.commit()
    return {"document_id": document_id, "version_no": new_no,
            "restored_from": target_version_no, "version_id": new_ver.id}


def disable_profile(s: Session, document_id: str) -> dict:
    prof = s.execute(select(DiProfile).where(DiProfile.document_id == document_id)).scalar_one_or_none()
    if prof is None:
        raise LookupError("Profile 不存在")
    prof.status = ProfileStatus.DISABLED.value
    prof.published_payload = None  # 立即退出正式检索
    prof.draft_updated_at = _now()
    s.commit()
    return {"document_id": document_id, "status": prof.status}


def list_versions(s: Session, document_id: str) -> list[dict]:
    rows = s.execute(select(DiProfileVersion).where(
        DiProfileVersion.document_id == document_id).order_by(DiProfileVersion.version_no)).scalars().all()
    return [{"version_id": r.id, "document_id": r.document_id, "version_no": r.version_no,
             "status": r.status, "change_note": r.change_note, "created_at": r.created_at,
             "created_by": r.created_by} for r in rows]


def get_version_diff(s: Session, document_id: str, v1: int, v2: int) -> dict:
    """轻量 diff：返回两版本各字段的变更摘要。"""
    rows = s.execute(select(DiProfileVersion).where(DiProfileVersion.document_id == document_id)).scalars().all()
    by_no = {r.version_no: r for r in rows}
    if v1 not in by_no or v2 not in by_no:
        raise LookupError("版本不存在")
    p1, p2 = by_no[v1].payload or {}, by_no[v2].payload or {}
    fields = ["title", "category_id", "document_type", "summary"]
    diff = {}
    for f in fields:
        if (p1.get(f) or "") != (p2.get(f) or ""):
            diff[f] = {"v1": p1.get(f), "v2": p2.get(f)}
    for f, label in [("keywords", "关键词"), ("tags", "标签"), ("example_question_ids", "典型问题")]:
        a = [x.get("text", x) if isinstance(x, dict) else x for x in (p1.get(f) or [])]
        b = [x.get("text", x) if isinstance(x, dict) else x for x in (p2.get(f) or [])]
        added = [x for x in b if x not in a]
        removed = [x for x in a if x not in b]
        if added or removed:
            diff[label] = {"added": added, "removed": removed}
    ents1 = {e.get("name") for e in (p1.get("entities") or [])}
    ents2 = {e.get("name") for e in (p2.get("entities") or [])}
    if ents1 != ents2:
        diff["entities"] = {"added": sorted(ents2 - ents1), "removed": sorted(ents1 - ents2)}
    return {"v1": v1, "v2": v2, "diff": diff}
