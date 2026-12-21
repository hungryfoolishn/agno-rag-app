"""Document Intelligence API 路由（/api/di/*）。

写操作需要 X-DI-Token（模拟环境保护，非企业级认证——局限见 06 文档）。
"""
import asyncio
import json
import logging

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config as dcfg
from ..contracts import (AttributeDefinition, AttributeTemplate, BusinessCategory,
                         BusinessEntity, BusinessKeyword, DocumentProfile,
                         ExampleQuestion, ProfileStatus, RetrievalMode)
from ...config import settings as app_settings
from ..database import get_session
from ..governance_services import (AttributeService, CategoryService, EntityService,
                                   KeywordService, QuestionService, seed_default_templates)
from ..indexing_service import build_pending, mark_stale_for_document
from ..profile_service import (get_profile, list_sections, mark_source_changes,
                               refresh_sections_async, save_profile)
from ..publishing_service import (PublishError, disable_profile, get_version_diff,
                                  list_versions, publish, rollback)
from ..sync_service import list_documents, sync_documents
from app.weknora_client import WeKnoraClient
from .retrieval_api import router as retrieval_router

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/di", tags=["document-intelligence"])
router.include_router(retrieval_router)

_client: WeKnoraClient | None = None


def get_client() -> WeKnoraClient:
    global _client
    if _client is None:
        _client = WeKnoraClient(app_settings.weknora_base_url, app_settings.weknora_api_key)
    return _client


def require_admin(x_di_token: str | None = Header(default=None)):
    """写操作保护。未配置 token 时仅限本机开发（显式声明局限）。"""
    if dcfg.DI_ADMIN_TOKEN:
        if x_di_token != dcfg.DI_ADMIN_TOKEN:
            raise HTTPException(403, "需要 X-DI-Token 管理令牌")
    else:
        logger.warning("DI_ADMIN_TOKEN 未配置，管理接口未鉴权（仅限模拟环境）")


# ---------------- 同步与文档目录 ----------------

@router.post("/sync")
async def sync(_: None = Depends(require_admin), kb_ids: list[str] | None = None):
    async def _run():
        s = get_session()
        try:
            stats = await sync_documents(get_client(), kb_ids, s)
            changed = await asyncio.to_thread(mark_source_changes, s)
            stats["source_changed"] = changed
            return stats
        finally:
            s.close()
    return await _run()


@router.get("/sync/status")
async def sync_status():
    s = get_session()
    try:
        from ..models import SyncState
        st = s.get(__import__("app.document_intelligence.models", fromlist=["SyncState"]).SyncState, "singleton")
        docs = list_documents(s)
        return {"last_sync_at": st.last_sync_at if st else None,
                "last_stats": st.stats if st else None, "documents": docs}
    finally:
        s.close()


@router.get("/documents")
async def documents(include_missing: bool = False):
    s = get_session()
    try:
        return await asyncio.to_thread(list_documents, s, include_missing)
    finally:
        s.close()


# ---------------- Profile ----------------

class ProfileSaveRequest(BaseModel):
    profile: DocumentProfile


@router.get("/profiles/{document_id}")
async def get_profile_api(document_id: str):
    s = get_session()
    try:
        p = await asyncio.to_thread(get_profile, s, document_id)
        if p is None:
            # 未维护过：返回骨架
            doc = s.get(__import__("app.document_intelligence.models", fromlist=["DiDocument"]).DiDocument, document_id)
            if doc is None:
                raise HTTPException(404, "文档未同步")
            return {"document_id": document_id, "title": doc.title, "status": "NOT_CREATED",
                    "keywords": [], "entities": [], "tags": [], "summary": "",
                    "attributes": {}, "source": {"knowledge_base_id": doc.knowledge_base_id,
                    "knowledge_id": doc.knowledge_id, "title": doc.title,
                    "source_revision": doc.source_revision}}
        return p
    finally:
        s.close()


@router.put("/profiles/{document_id}")
async def save_profile_api(document_id: str, req: ProfileSaveRequest,
                           base_updated_at: str | None = None,
                           _: None = Depends(require_admin)):
    s = get_session()
    try:
        try:
            return await asyncio.to_thread(save_profile, s, document_id, req.profile, base_updated_at)
        except PermissionError as e:
            raise HTTPException(409, str(e))
        except LookupError as e:
            raise HTTPException(404, str(e))
    finally:
        s.close()


@router.post("/profiles/{document_id}/sections")
async def refresh_sections(document_id: str, _: None = Depends(require_admin)):
    s = get_session()
    try:
        try:
            return await refresh_sections_async(s, get_client(), document_id)
        except LookupError as e:
            raise HTTPException(404, str(e))
    finally:
        s.close()


@router.get("/profiles/{document_id}/sections")
async def get_sections(document_id: str):
    s = get_session()
    try:
        return await asyncio.to_thread(list_sections, s, document_id)
    finally:
        s.close()


# ---------------- 分类 ----------------

@router.get("/categories")
async def categories():
    s = get_session()
    try:
        return await asyncio.to_thread(CategoryService.list_tree, s)
    finally:
        s.close()


class CategoryBody(BaseModel):
    category: BusinessCategory


@router.post("/categories")
async def create_category(body: CategoryBody, _: None = Depends(require_admin)):
    s = get_session()
    try:
        try:
            return await asyncio.to_thread(CategoryService.create, s, body.category)
        except ValueError as e:
            raise HTTPException(400, str(e))
    finally:
        s.close()


@router.put("/categories/{cat_id}")
async def update_category(cat_id: str, body: CategoryBody, _: None = Depends(require_admin)):
    s = get_session()
    try:
        try:
            return await asyncio.to_thread(CategoryService.update, s, cat_id, body.category)
        except (ValueError, LookupError) as e:
            raise HTTPException(400, str(e))
    finally:
        s.close()


@router.delete("/categories/{cat_id}")
async def delete_category(cat_id: str, _: None = Depends(require_admin)):
    s = get_session()
    try:
        try:
            await asyncio.to_thread(CategoryService.delete, s, cat_id)
            return {"ok": True}
        except (ValueError, LookupError) as e:
            raise HTTPException(400, str(e))
    finally:
        s.close()


# ---------------- 实体与别名 ----------------

@router.get("/entities")
async def entities(scope: str | None = None):
    s = get_session()
    try:
        return await asyncio.to_thread(EntityService.list_all, s, scope)
    finally:
        s.close()


class EntityBody(BaseModel):
    entity: BusinessEntity


@router.post("/entities")
async def create_entity(body: EntityBody, _: None = Depends(require_admin)):
    s = get_session()
    try:
        result = await asyncio.to_thread(EntityService.create, s, body.entity)
        return result
    finally:
        s.close()


@router.put("/entities/{entity_id}")
async def update_entity(entity_id: str, body: EntityBody, _: None = Depends(require_admin)):
    s = get_session()
    try:
        try:
            return await asyncio.to_thread(EntityService.update, s, entity_id, body.entity)
        except LookupError as e:
            raise HTTPException(404, str(e))
    finally:
        s.close()


@router.delete("/entities/{entity_id}")
async def delete_entity(entity_id: str, _: None = Depends(require_admin)):
    s = get_session()
    try:
        await asyncio.to_thread(EntityService.delete, s, entity_id)
        return {"ok": True}
    finally:
        s.close()


class AliasBody(BaseModel):
    alias: str


@router.post("/entities/{entity_id}/aliases")
async def add_alias(entity_id: str, body: AliasBody, _: None = Depends(require_admin)):
    s = get_session()
    try:
        try:
            warnings = await asyncio.to_thread(EntityService.add_alias, s, entity_id, body.alias)
            return {"ok": True, "warnings": warnings}
        except LookupError as e:
            raise HTTPException(404, str(e))
    finally:
        s.close()


@router.delete("/entities/aliases/{alias_id}")
async def remove_alias(alias_id: str, _: None = Depends(require_admin)):
    s = get_session()
    try:
        await asyncio.to_thread(EntityService.remove_alias, s, alias_id)
        return {"ok": True}
    finally:
        s.close()


# ---------------- 业务关键词 ----------------

@router.get("/keywords")
async def keywords():
    s = get_session()
    try:
        return await asyncio.to_thread(KeywordService.list_all, s)
    finally:
        s.close()


class KeywordBody(BaseModel):
    keyword: BusinessKeyword


@router.post("/keywords")
async def create_keyword(body: KeywordBody, _: None = Depends(require_admin)):
    s = get_session()
    try:
        return await asyncio.to_thread(KeywordService.create, s, body.keyword)
    finally:
        s.close()


@router.put("/keywords/{kw_id}")
async def update_keyword(kw_id: str, body: KeywordBody, _: None = Depends(require_admin)):
    s = get_session()
    try:
        try:
            return await asyncio.to_thread(KeywordService.update, s, kw_id, body.keyword)
        except LookupError as e:
            raise HTTPException(404, str(e))
    finally:
        s.close()


@router.delete("/keywords/{kw_id}")
async def delete_keyword(kw_id: str, _: None = Depends(require_admin)):
    s = get_session()
    try:
        await asyncio.to_thread(KeywordService.delete, s, kw_id)
        return {"ok": True}
    finally:
        s.close()


# ---------------- 典型问题 ----------------

@router.get("/documents/{document_id}/questions")
async def list_questions(document_id: str):
    s = get_session()
    try:
        return await asyncio.to_thread(QuestionService.list_by_document, s, document_id)
    finally:
        s.close()


class QuestionBody(BaseModel):
    question: ExampleQuestion


@router.post("/documents/{document_id}/questions")
async def create_question(document_id: str, body: QuestionBody, _: None = Depends(require_admin)):
    s = get_session()
    try:
        body.question.document_id = document_id
        return await asyncio.to_thread(QuestionService.create, s, body.question)
    finally:
        s.close()


@router.put("/questions/{qid}")
async def update_question(qid: str, body: QuestionBody, _: None = Depends(require_admin)):
    s = get_session()
    try:
        try:
            return await asyncio.to_thread(QuestionService.update, s, qid, body.question)
        except LookupError as e:
            raise HTTPException(404, str(e))
    finally:
        s.close()


@router.delete("/questions/{qid}")
async def delete_question(qid: str, _: None = Depends(require_admin)):
    s = get_session()
    try:
        await asyncio.to_thread(QuestionService.delete, s, qid)
        return {"ok": True}
    finally:
        s.close()


class BatchEnableBody(BaseModel):
    ids: list[str]
    enabled: bool = True


@router.post("/questions/batch-enable")
async def batch_enable_questions(body: BatchEnableBody, _: None = Depends(require_admin)):
    s = get_session()
    try:
        n = await asyncio.to_thread(QuestionService.batch_enable, s, body.ids, body.enabled)
        return {"updated": n}
    finally:
        s.close()


# ---------------- 动态属性 ----------------

@router.get("/attribute-templates")
async def attribute_templates():
    s = get_session()
    try:
        return await asyncio.to_thread(AttributeService.list_templates, s)
    finally:
        s.close()


class TemplateBody(BaseModel):
    template: AttributeTemplate


@router.post("/attribute-templates")
async def create_template(body: TemplateBody, _: None = Depends(require_admin)):
    s = get_session()
    try:
        return await asyncio.to_thread(AttributeService.create_template, s, body.template)
    finally:
        s.close()


class DefinitionBody(BaseModel):
    definition: AttributeDefinition


@router.post("/attribute-templates/{template_id}/definitions")
async def add_definition(template_id: str, body: DefinitionBody, _: None = Depends(require_admin)):
    s = get_session()
    try:
        body.definition.template_id = template_id
        return await asyncio.to_thread(AttributeService.add_definition, s, template_id, body.definition)
    finally:
        s.close()


class AttrValuesBody(BaseModel):
    values: dict[str, str]


@router.put("/documents/{document_id}/attributes")
async def set_attributes(document_id: str, body: AttrValuesBody, _: None = Depends(require_admin)):
    s = get_session()
    try:
        result = await asyncio.to_thread(AttributeService.set_document_attributes,
                                         s, document_id, body.values)
        if not result["ok"]:
            raise HTTPException(400, "; ".join(result["errors"]))
        return result
    finally:
        s.close()


# ---------------- 发布与版本 ----------------

class PublishBody(BaseModel):
    base_updated_at: str | None = None


@router.post("/profiles/{document_id}/publish")
async def publish_api(document_id: str, body: PublishBody | None = None,
                      _: None = Depends(require_admin)):
    s = get_session()
    try:
        try:
            result = await asyncio.to_thread(
                publish, s, document_id,
                body.base_updated_at if body else None, "studio")
            mark = await asyncio.to_thread(mark_stale_for_document, s, document_id)
            await asyncio.to_thread(build_pending, s)
            return {**result, "indexing": mark}
        except (PublishError, LookupError) as e:
            raise HTTPException(400, str(e))
        except PermissionError as e:
            raise HTTPException(409, str(e))
    finally:
        s.close()


class RollbackBody(BaseModel):
    target_version_no: int


@router.post("/profiles/{document_id}/rollback")
async def rollback_api(document_id: str, body: RollbackBody, _: None = Depends(require_admin)):
    s = get_session()
    try:
        try:
            result = await asyncio.to_thread(rollback, s, document_id, body.target_version_no)
            await asyncio.to_thread(mark_stale_for_document, s, document_id)
            await asyncio.to_thread(build_pending, s)
            return result
        except (PublishError, LookupError) as e:
            raise HTTPException(400, str(e))
    finally:
        s.close()


@router.post("/profiles/{document_id}/disable")
async def disable_api(document_id: str, _: None = Depends(require_admin)):
    s = get_session()
    try:
        try:
            return await asyncio.to_thread(disable_profile, s, document_id)
        except LookupError as e:
            raise HTTPException(404, str(e))
    finally:
        s.close()


@router.get("/profiles/{document_id}/versions")
async def versions_api(document_id: str):
    s = get_session()
    try:
        return await asyncio.to_thread(list_versions, s, document_id)
    finally:
        s.close()


@router.get("/profiles/{document_id}/versions/diff")
async def diff_api(document_id: str, v1: int, v2: int):
    s = get_session()
    try:
        try:
            return await asyncio.to_thread(get_version_diff, s, document_id, v1, v2)
        except LookupError as e:
            raise HTTPException(404, str(e))
    finally:
        s.close()


# ---------------- 索引 ----------------

@router.post("/index/build")
async def build_index(_: None = Depends(require_admin)):
    s = get_session()
    try:
        return await asyncio.to_thread(build_pending, s)
    finally:
        s.close()


# ---------------- AI 富化（Phase 4） ----------------

class EnrichBody(BaseModel):
    document_id: str


@router.post("/enrichment/generate")
async def enrich(body: EnrichBody, _: None = Depends(require_admin)):
    if not dcfg.DI_AI_ENRICHMENT_ENABLED:
        raise HTTPException(400, "AI 富化已关闭（DI_AI_ENRICHMENT_ENABLED=false），人工维护功能不受影响")
    s = get_session()
    try:
        from ..models import DiDocument
        doc = s.get(__import__("app.document_intelligence.models", fromlist=["DiDocument"]).DiDocument, body.document_id)
        if doc is None:
            raise HTTPException(404, "文档未同步")
        chunks = await get_client().get_chunks(doc.knowledge_id)
        if not chunks:
            try:
                k = await get_client().get_knowledge(doc.knowledge_id)
                content = k.get("summary") or ""
                chunks = [{"chunk_index": 0, "content": content, "id": "raw:0"}] if content else []
            except Exception:
                chunks = []
        tags = [t.get("name") for t in await get_client().list_tags(doc.knowledge_base_id)]
        cats = [c["name"] for c in await asyncio.to_thread(CategoryService.list_tree, s)]
        svc = EnrichmentServiceSingleton.get()
        sug = await svc.generate(chunks, tags, cats)
        return sug.model_dump()
    finally:
        s.close()


class EnrichmentServiceSingleton:
    _svc = None

    @classmethod
    def get(cls):
        if cls._svc is None:
            from ..enrichment_service import EnrichmentService
            cls._svc = EnrichmentService()
        return cls._svc


@router.post("/bootstrap")
async def bootstrap(_: None = Depends(require_admin)):
    """幂等初始化：建表、预置模板、默认范围配置、从已发布 Profile 播种实体/关键词。"""
    from ..database import init_schema
    await asyncio.to_thread(init_schema)
    s = get_session()
    try:
        await asyncio.to_thread(seed_default_templates, s)
        created_scope = False
        from ..models import DiScopeConfig
        if not s.execute(select(DiScopeConfig)).scalars().first():
            kbs = [kb["id"] for kb in await get_client().list_knowledge_bases_detailed()]
            s.add(DiScopeConfig(name="默认全库授权(CN)", cn_en="CN",
                                kb_ids=kbs, document_ids=None, tag_ids=None))
            s.commit()
            created_scope = True
        from ..seed_service import seed_from_profiles, seed_standard_entities
        seed_stats = await asyncio.to_thread(seed_from_profiles, s)
        seed_stats["standard"] = await asyncio.to_thread(seed_standard_entities, s)
        return {"ok": True, "created_default_scope": created_scope, "seed": seed_stats}
    finally:
        s.close()
