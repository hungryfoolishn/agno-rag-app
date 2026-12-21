import json
"""从已发布 Profile 导入实体库与全局关键词库（幂等，AI 来源标记）。"""
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from .contracts import BusinessEntity, BusinessKeyword
from .governance_services import EntityService, KeywordService
from .models import DiDocument, DiKeyword, DiKeywordDocument, DiProfile

logger = logging.getLogger(__name__)


def seed_from_profiles(s: Session) -> dict:
    stats = {"entities_created": 0, "aliases_added": 0, "keywords_created": 0, "links": 0}
    rows = s.execute(select(DiProfile, DiDocument).join(
        DiDocument, DiDocument.id == DiProfile.document_id)).all()
    for prof, doc in rows:
        if prof.status != "PUBLISHED" or prof.published_payload is None:
            continue
        payload = prof.published_payload
        # 实体
        for ent in (payload.get("entities") or []):
            name = (ent.get("name") or "").strip()
            if not name:
                continue
            existing = None
            for e in EntityService.list_all(s):
                if e["standard_name"].casefold() == name.casefold():
                    existing = e
                    break
            if existing is None:
                r = EntityService.create(s, BusinessEntity(
                    standard_name=name, aliases=[a for a in (ent.get("aliases") or []) if a],
                    entity_type="product"))
                stats["entities_created"] += 1
                eid = r["id"]
            else:
                eid = existing["id"]
            for a in (ent.get("aliases") or []):
                try:
                    EntityService.add_alias(s, eid, a)
                    stats["aliases_added"] += 1
                except Exception:
                    pass
        # 关键词（文档级 payload 的 → 全局词库 + 关联）
        for kw in (payload.get("keywords") or []):
            text = (kw.get("text") if isinstance(kw, dict) else kw or "").strip()
            if not text:
                continue
            existing_kw = s.execute(select(DiKeyword).where(
                DiKeyword.standard_text == text)).scalar_one_or_none()
            if existing_kw is None:
                r = KeywordService.create(s, BusinessKeyword(
                    standard_text=text, is_core=bool(kw.get("is_core")) if isinstance(kw, dict) else False,
                    weight=float(kw.get("weight", 0.5)) if isinstance(kw, dict) else 0.5,
                    source="AI", review_status="CONFIRMED", document_ids=[doc.id]))
                stats["keywords_created"] += 1
            else:
                exists_link = s.execute(select(DiKeywordDocument).where(
                    DiKeywordDocument.keyword_id == existing_kw.id,
                    DiKeywordDocument.document_id == doc.id)).scalar_one_or_none()
                if exists_link is None:
                    s.add(DiKeywordDocument(keyword_id=existing_kw.id, document_id=doc.id))
                    stats["links"] += 1
        s.commit()
    s.commit()
    return stats


STANDARD_ENTITIES = [
    {"standard_name": "昆仑数据库", "aliases": ["昆仑DB", "KLDB", "KunlunDB", "昆仑"], "code": "KL-9.2",
     "docs": ["kunlun-db.md"]},
    {"standard_name": "星链网关", "aliases": ["SL-GW4000", "StarLink-GW", "星链"], "code": "SL-GW4000",
     "docs": ["starlink-gateway.md"]},
    {"standard_name": "朱雀防火墙", "aliases": ["朱雀", "ZQ-FW9000", "ZhuqueFW"], "code": "ZQ-FW9000",
     "docs": ["zhuque-firewall.md"]},
    {"standard_name": "麒麟充电桩", "aliases": ["麒麟", "QC-480", "QilinCharger"], "code": "QC-480",
     "docs": ["qilin-charger.md"]},
    {"standard_name": "白泽AI助手", "aliases": ["白泽", "BaizeBot"], "code": "BAIZE",
     "docs": ["baize-ai.md"]},
    {"standard_name": "玄武门禁系统", "aliases": ["玄武", "XW-256", "XuanwuGuard"], "code": "XW-256",
     "docs": ["xuanwu-access.md"]},
    {"standard_name": "青鸾客服机器人", "aliases": ["青鸾", "QL-5.1", "QingluanServe"], "code": "QL-5.1",
     "docs": ["qingluan-bot.md"]},
    {"standard_name": "腾蛇数据大屏", "aliases": ["腾蛇", "TS-3.0", "TengsheViz"], "code": "TS-3.0",
     "docs": ["tengshe-dashboard.md"]},
    {"standard_name": "烛龙日志平台", "aliases": ["烛龙", "ZL-4.2", "ZhulongLog"], "code": "ZL-4.2",
     "docs": ["zhulong-log.md"]},
    {"standard_name": "极光计划", "aliases": ["AURORA", "AURORA-2026", "极光"], "code": "AURORA-2026",
     "docs": ["aurora-platform.md"]},
]


def seed_standard_entities(s: Session) -> dict:
    """预置标准实体（模拟数据，幂等）：按标题关联文档。"""
    stats = {"created": 0, "linked_docs": 0, "skipped": 0}
    docs = {d.title: d.id for d in s.execute(select(DiDocument)).scalars().all()}
    existing = {e["standard_name"]: e["id"] for e in EntityService.list_all(s)}
    for ent in STANDARD_ENTITIES:
        if ent["standard_name"] in existing:
            eid = existing[ent["standard_name"]]
            stats["skipped"] += 1
        else:
            r = EntityService.create(s, BusinessEntity(
                standard_name=ent["standard_name"], aliases=ent["aliases"],
                standard_code=ent["code"], entity_type="product"))
            eid = r["id"]
            existing[ent["standard_name"]] = eid
            stats["created"] += 1
        for title in ent["docs"]:
            doc_id = docs.get(title)
            if doc_id is None:
                continue
            # Raw SQL jsonb 更新（绕过 ORM 变更检测怪异行为，已验证可靠）
            from sqlalchemy import text as _text
            ent_json = json.dumps({"name": ent["standard_name"],
                                   "aliases": ent["aliases"], "entity_id": eid},
                                  ensure_ascii=False)
            cond = json.dumps({"name": ent["standard_name"]}, ensure_ascii=False)
            with s.get_bind().begin() as conn:
                row = conn.execute(_text(
                    "SELECT (p.payload @> CAST(:cond AS jsonb)) AS has_payload, "
                    "(p.published_payload @> CAST(:cond AS jsonb)) AS has_pub "
                    "FROM di_profiles p WHERE p.document_id = :did"),
                    {"cond": cond, "did": doc_id}).fetchone()
                if row and not (row.has_payload and row.has_pub):
                    if not row.has_payload:
                        conn.execute(_text(
                            "UPDATE di_profiles SET payload = jsonb_set(CAST(payload AS jsonb), "
                            "'{entities,-1}', CAST(:ent AS jsonb)) WHERE document_id = :did"),
                            {"ent": ent_json, "did": doc_id})
                    if not row.has_pub:
                        conn.execute(_text(
                            "UPDATE di_profiles SET published_payload = jsonb_set(CAST(published_payload AS jsonb), "
                            "'{entities,-1}', CAST(:ent AS jsonb)) WHERE document_id = :did "
                            "AND published_payload IS NOT NULL"),
                            {"ent": ent_json, "did": doc_id})
                    stats["linked_docs"] += 1
    return stats
