"""Document Profile 服务：读取/保存（乐观锁）/原文变更标记/章节持久化。"""
import json
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .contracts import DocumentProfile, ProfileStatus, SourceStatus
from .database import get_session
from .models import (DiDocument, DiProfile, DiProfileVersion, DiSection,
                     DiDocumentAttribute)
from .section_parser import build_sections
from app.weknora_client import WeKnoraClient

logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def get_profile(s: Session, document_id: str) -> dict | None:
    prof = s.execute(select(DiProfile).where(DiProfile.document_id == document_id)).scalar_one_or_none()
    if prof is None:
        return None
    doc = s.get(DiDocument, document_id)
    attrs = {r.code: r.value for r in s.execute(select(DiDocumentAttribute).where(
        DiDocumentAttribute.document_id == document_id)).scalars().all()}
    payload = dict(prof.payload or {})
    payload["document_id"] = document_id
    payload["status"] = prof.status  # 以数据库状态为准（发布后不再是 DRAFT）
    payload["source_status"] = prof.source_status
    payload["attributes"] = {**(payload.get("attributes") or {}), **attrs}
    payload["published_version_id"] = prof.published_version_id
    payload["version_no"] = prof.version_no
    payload["base_updated_at"] = prof.draft_updated_at
    payload["source"] = {
        "knowledge_base_id": doc.knowledge_base_id if doc else "",
        "knowledge_id": doc.knowledge_id if doc else "",
        "title": doc.title if doc else payload.get("title", ""),
        "parse_status": doc.parse_status if doc else "",
        "enable_status": doc.enable_status if doc else "",
        "source_revision": doc.source_revision if doc else "",
        "missing_since": doc.missing_since if doc else "",
    }
    return payload


def _identity(s: Session, document_id: str, profile: DocumentProfile) -> DocumentProfile:
    doc = s.get(DiDocument, document_id)
    if doc is None:
        raise LookupError("文档未同步，请先执行知识同步")
    from .contracts import KnowledgeIdentity
    profile.document_id = document_id
    profile.identity = KnowledgeIdentity(
        knowledge_base_id=doc.knowledge_base_id,
        knowledge_id=doc.knowledge_id,
        source_revision=doc.source_revision,
    )
    profile.title = profile.title or doc.title
    return profile


def save_profile(s: Session, document_id: str, profile: DocumentProfile,
                 base_updated_at: str | None) -> dict:
    """保存草稿（乐观锁：base_updated_at 不匹配返回 Conflict）。不自动覆盖已发布版。"""
    prof = s.execute(select(DiProfile).where(DiProfile.document_id == document_id)).scalar_one_or_none()
    if prof is None:
        doc = s.get(DiDocument, document_id)
        if doc is None:
            raise LookupError("文档未同步")
        prof = DiProfile(document_id=document_id, payload={})
        s.add(prof)
    if base_updated_at and prof.draft_updated_at and prof.draft_updated_at != base_updated_at:
        raise PermissionError("CONFLICT: 配置已被他人修改（base_updated_at 不匹配），请刷新后重试")
    profile = _identity(s, document_id, profile)
    # 已确认字段保护：已在 PUBLISHED 的 payload 中由人工确认的 keywords/entities 不会被 AI 覆盖
    prof.payload = profile.model_dump(mode="json", exclude={"base_updated_at", "published_version_id", "version_no"})
    prof.status = profile.status.value if isinstance(profile.status, ProfileStatus) else str(profile.status)
    if profile.category_id:
        prof.category_id = profile.category_id
    if hasattr(profile, 'attribute_template_id'):
        prof.payload = dict(prof.payload or {}) | {'attribute_template_id': profile.attribute_template_id}
    prof.draft_updated_at = _now()
    prof.updated_at = prof.draft_updated_at
    s.commit()
    return {"document_id": document_id, "base_updated_at": prof.draft_updated_at, "status": prof.status}


def mark_source_changes(s: Session):
    """原文 revision 变化或文档缺失时，标记 profile SOURCE_CHANGED/DELETED 并保留历史。"""
    rows = s.execute(select(DiProfile, DiDocument).join(
        DiDocument, DiDocument.id == DiProfile.document_id)).all()
    changed = 0
    for prof, doc in rows:
        if doc.missing_since:
            prof.source_status = SourceStatus.DELETED.value
            changed += 1
        elif prof.source_status == SourceStatus.DELETED.value:
            prof.source_status = SourceStatus.SOURCE_CHANGED.value  # 复活但需审核
            changed += 1
        elif doc.source_revision != (prof.payload or {}).get("identity", {}).get("source_revision"):
            if prof.source_status == SourceStatus.OK.value:
                prof.source_status = SourceStatus.SOURCE_CHANGED.value
                changed += 1
    s.commit()
    return changed


async def refresh_sections_async(s: Session, client: WeKnoraClient, document_id: str) -> dict:
    """从 WeKnora chunks 重建章节树（幂等替换）。"""
    doc = s.get(DiDocument, document_id)
    if doc is None:
        raise LookupError("文档未同步")
    chunks = await client.get_chunks(doc.knowledge_id)
    sections, ok = build_sections(document_id, chunks, doc.source_revision)
    s.query(DiSection).filter(DiSection.document_id == document_id).delete()
    for sec in sections:
        s.add(DiSection(**sec.model_dump()))
    s.commit()
    return {"structure_available": ok, "section_count": len(sections)}


def list_sections(s: Session, document_id: str) -> dict:
    rows = s.execute(select(DiSection).where(DiSection.document_id == document_id)
                     .order_by(DiSection.sort_no)).scalars().all()
    return {
        "structure_available": bool(rows),
        "sections": [{"section_id": r.id, "document_id": r.document_id,
                      "parent_section_id": r.parent_section_id, "title": r.title,
                      "heading_level": r.heading_level, "section_path": r.section_path,
                      "source_anchor": r.source_anchor, "content_head": r.content_head,
                      "source_revision": r.source_revision, "sort_no": r.sort_no}
                     for r in rows],
    }
