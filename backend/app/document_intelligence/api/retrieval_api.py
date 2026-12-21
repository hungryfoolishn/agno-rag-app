"""检索与验证 Lab API（/api/di/retrieval/*）。"""
import asyncio
import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ...config import settings as app_settings
from .. import config as dcfg
from ..contracts import RetrievalMode
from ..database import get_session
from ..retrieval.orchestrator import RetrievalOrchestrator
from app.weknora_client import WeKnoraClient

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/retrieval", tags=["retrieval"])

_client: WeKnoraClient | None = None


def _client_get() -> WeKnoraClient:
    global _client
    if _client is None:
        _client = WeKnoraClient(app_settings.weknora_base_url, app_settings.weknora_api_key)
    return _client


class RetrievalRequest(BaseModel):
    query: str
    mode: RetrievalMode | None = None          # 缺省用服务端配置
    kb_ids: list[str] | None = None
    document_ids: list[str] | None = None
    cn_en: str = "CN"
    top_k: int | None = None
    draft_preview: bool = False                # 草稿预览（仅 Lab；正式检索不读草稿）
    channels: list[str] | None = None          # 单通道实验用（entity/keyword/summary/example_question）


@router.post("/search")
async def search(req: RetrievalRequest):
    s = get_session()
    try:
        orch = RetrievalOrchestrator(_client_get())
        try:
            return (await orch.retrieve(
                s, req.query, requested_mode=req.mode,
                request_kb_ids=req.kb_ids, request_document_ids=req.document_ids,
                cn_en=req.cn_en, top_k=req.top_k,
                draft_preview=req.draft_preview,
                channels_filter=req.channels)).model_dump()
        except ValueError as e:
            raise HTTPException(400, str(e))
    finally:
        s.close()


@router.get("/config")
async def retrieval_config():
    s = get_session()
    try:
        from ..indexing_service import is_index_ready
        from ..retrieval.scope import resolve_scope
        scope = resolve_scope(s, None, None, "CN")
        return {"default_mode": dcfg.DI_RETRIEVAL_MODE,
                "modes": [m.value for m in RetrievalMode],
                "top_k": dcfg.DI_TOP_K,
                "channel_weights": dcfg.CHANNEL_WEIGHTS,
                "index_ready": is_index_ready(s),
                "scope": scope.model_dump(),
                "ai_enrichment_enabled": dcfg.DI_AI_ENRICHMENT_ENABLED}
    finally:
        s.close()
