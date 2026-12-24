"""Studio BFF API（/api/studio/*）。复用 DI 服务，不重复建设。"""
import asyncio
import json
import logging

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel

from ..config import settings, RAG_ENABLED, TRACE_ENABLED
from ..document_intelligence.database import get_session, init_schema
from ..document_intelligence.governance_services import CategoryService
from ..weknora_client import WeKnoraClient
from . import observability, service
from .sso import router as sso_router

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/studio", tags=["studio"])
router.include_router(sso_router)

_client: WeKnoraClient | None = None


def get_client() -> WeKnoraClient:
    global _client
    if _client is None:
        _client = WeKnoraClient(settings.weknora_base_url, settings.weknora_api_key)
    return _client


class IssueCreate(BaseModel):
    title: str | None = None
    description: str = ""
    issue_type: str = "OTHER"
    secondary_type: str | None = None
    priority: str = "P2"
    source: str = "manual"
    kb_id: str | None = None
    run_id: str | None = None
    session_id: str | None = None
    message_id: int | None = None
    trace_id: str | None = None
    original_question: str = ""
    original_answer: str = ""
    expected_answer: str = ""
    expected_document_ids: list[str] = []


class IssuePatch(BaseModel):
    status: str | None = None
    assignee: str | None = None
    priority: str | None = None
    issue_type: str | None = None
    resolution_summary: str | None = None
    comment: str | None = None
    knowledge_ref: str | None = None
    regression_added: bool | None = None


class ValidationBody(BaseModel):
    stage: str = "published"  # before/draft_preview/published/latest
    query: str = ""
    result: dict = {}
    hit_expected: bool | None = None
    note: str = ""


@router.get("/context")
async def context():
    """全局上下文（BFF 下发，替代前端硬编码）。"""
    s = get_session()
    try:
        from ..document_intelligence import config as dcfg
        from ..document_intelligence.retrieval.scope import resolve_scope
        from ..document_intelligence.indexing_service import is_index_ready
        kbs = []
        try:
            kbs = await get_client().list_knowledge_bases_detailed()
        except Exception as e:
            logger.warning("kb list failed: %s", e)
        scope = resolve_scope(s, None, None, "CN")
        return {
            "service": "UR Intelligence Studio",
            "model": settings.llm_model,
            "links": {
                "langfuse": settings.langfuse_public_host if TRACE_ENABLED else None,
            },
            "trace_available": TRACE_ENABLED,
            "rag_available": RAG_ENABLED,
            "knowledge_bases": [{"id": kb.get("id"), "name": kb.get("name"),
                                 "description": kb.get("description")} for kb in kbs],
            "scope": scope.model_dump(),
            "retrieval": {"default_mode": dcfg.DI_RETRIEVAL_MODE, "top_k": dcfg.DI_TOP_K,
                          "index_ready": is_index_ready(s)},
            "categories": await asyncio.to_thread(CategoryService.list_tree, s),
        }
    finally:
        s.close()


# ---------- Runs ----------

@router.get("/runs")
async def runs(session_id: str | None = None, limit: int = 50):
    s = get_session()
    try:
        return await asyncio.to_thread(service.list_runs, s, session_id, limit)
    finally:
        s.close()


@router.get("/runs/{run_id}")
async def run_detail(run_id: str):
    s = get_session()
    try:
        r = await asyncio.to_thread(service.get_run, s, run_id)
        if r is None:
            raise HTTPException(404, "run 不存在")
        return r
    finally:
        s.close()


@router.get("/messages/{message_id}/context")
async def message_context(message_id: int, session_id: str = Query(...)):
    s = get_session()
    try:
        r = await asyncio.to_thread(service.run_context_for_message, s, session_id, message_id)
        if r is None:
            raise HTTPException(404, "该消息没有关联的执行快照")
        return r
    finally:
        s.close()


# ---------- Documents 原文 ----------

@router.get("/documents/{document_id}/preview")
async def document_preview(document_id: str):
    """原文 Markdown（WeKnora chunks 按序拼装 + 章节结构）。"""
    s = get_session()
    try:
        from ..document_intelligence.models import DiDocument
        doc = s.get(DiDocument, document_id)
        if doc is None:
            raise HTTPException(404, "文档未同步")
        chunks = await get_client().get_chunks(doc.knowledge_id)
        ordered = sorted(chunks, key=lambda c: c.get("chunk_index") or 0)
        md = "\n\n".join(c.get("content") or "" for c in ordered)
        return {"document_id": document_id, "title": doc.title,
                "knowledge_base_id": doc.knowledge_base_id,
                "knowledge_id": doc.knowledge_id,
                "source_revision": doc.source_revision,
                "markdown": md,
                "chunks": [{"chunk_id": c.get("id"), "index": c.get("chunk_index"),
                            "content": (c.get("content") or "")[:2000]} for c in ordered]}
    finally:
        s.close()


# ---------- 文档上传（BFF 转发 WeKnora，免登录） ----------

@router.post("/documents/upload")
async def upload_document(kb_id: str = Form(...), file: UploadFile = File(...)):
    content = await file.read()
    if len(content) > 50 * 1024 * 1024:
        raise HTTPException(400, "文件超过 50MB 上限")
    fname = file.filename or "upload.md"
    try:
        resp = await get_client()._client.post(
            f"{get_client().base_url}/knowledge-bases/{kb_id}/knowledge/file",
            files={"file": (fname, content)},
            data={"fileName": fname},
        )
    except Exception as e:
        raise HTTPException(502, f"WeKnora 上传失败: {e}")
    if resp.status_code != 200:
        raise HTTPException(resp.status_code, f"WeKnora 返回 {resp.status_code}: {resp.text[:200]}")
    return resp.json()


# ---------- Issues ----------

@router.post("/issues")
async def create_issue(body: IssueCreate):
    s = get_session()
    try:
        try:
            return await asyncio.to_thread(service.create_issue, s, body.model_dump())
        except Exception as e:
            raise HTTPException(400, str(e))
    finally:
        s.close()


@router.get("/issues")
async def list_issues(status: str | None = None, issue_type: str | None = None,
                      q: str | None = None, limit: int = 100):
    s = get_session()
    try:
        return await asyncio.to_thread(service.list_issues, s, status, issue_type, q, limit)
    finally:
        s.close()


@router.get("/issues/{issue_id}")
async def issue_detail(issue_id: str):
    s = get_session()
    try:
        d = await asyncio.to_thread(service.get_issue, s, issue_id)
        if d is None:
            raise HTTPException(404, "问题不存在")
        return d
    finally:
        s.close()


@router.patch("/issues/{issue_id}")
async def patch_issue(issue_id: str, body: IssuePatch):
    s = get_session()
    try:
        try:
            return await asyncio.to_thread(service.update_issue, s, issue_id,
                                           body.model_dump(exclude_none=False))
        except LookupError as e:
            raise HTTPException(404, str(e))
        except ValueError as e:
            raise HTTPException(400, str(e))
    finally:
        s.close()


@router.post("/issues/{issue_id}/validate")
async def validate_issue(issue_id: str, body: ValidationBody):
    s = get_session()
    try:
        try:
            return await asyncio.to_thread(service.add_validation, s, issue_id, body.stage,
                                           body.query, body.result, body.hit_expected, body.note)
        except LookupError as e:
            raise HTTPException(404, str(e))
    finally:
        s.close()


@router.get("/issue-types")
async def issue_types():
    return {"types": service.ISSUE_TYPES}


# ---------- Observability ----------

@router.get("/traces")
async def traces(limit: int = 20, session_id: str | None = None, name: str | None = None):
    return await observability.list_traces(limit=limit, session_id=session_id, name=name)


@router.get("/traces/{trace_id}")
async def trace_detail(trace_id: str, deep: bool = False):
    d = await observability.get_trace(trace_id)
    if d.get("available") and d.get("found"):
        d["trace"] = observability.sanitize_trace(d["trace"], deep=deep)
    return d
