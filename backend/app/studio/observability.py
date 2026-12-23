"""Langfuse REST 适配器（BFF 代理）：凭据留在后端，前端不持有 secret key。"""
import logging
import os

import httpx

logger = logging.getLogger(__name__)

_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        from ..config import settings
        auth = (settings.langfuse_public_key, settings.langfuse_secret_key)
        _client = httpx.AsyncClient(base_url=settings.langfuse_host, auth=auth, timeout=30)
    return _client


async def _check_config() -> bool:
    from ..config import TRACE_ENABLED
    return TRACE_ENABLED


async def list_traces(limit: int = 20, session_id: str | None = None, name: str | None = None) -> dict:
    if not await _check_config():
        return {"available": False, "reason": "Langfuse 未配置", "data": []}
    params: dict = {"limit": min(limit, 100)}
    if session_id:
        params["sessionId"] = session_id
    if name:
        params["name"] = name
    try:
        resp = await _get_client().get("/api/public/traces", params=params)
        resp.raise_for_status()
        d = resp.json()
        return {"available": True, "data": d.get("data", []), "meta": d.get("meta")}
    except Exception as e:
        logger.warning("langfuse list failed: %s", e)
        return {"available": False, "reason": f"追踪服务暂不可用: {e}", "data": []}


async def get_trace(trace_id: str) -> dict:
    if not await _check_config():
        return {"available": False, "reason": "Langfuse 未配置"}
    try:
        resp = await _get_client().get(f"/api/public/traces/{trace_id}")
        if resp.status_code == 404:
            return {"available": True, "found": False}
        resp.raise_for_status()
        t = resp.json()
        observations = t.get("observations") or []
        # 构建执行树（父子结构）
        by_id = {o.get("id"): o for o in observations}
        roots = []
        for o in observations:
            parent = o.get("parentObservationId")
            if parent and parent in by_id:
                by_id[parent].setdefault("children", []).append(o)
            else:
                roots.append(o)
        t["observation_tree"] = roots
        return {"available": True, "found": True, "trace": t}
    except Exception as e:
        logger.warning("langfuse detail failed: %s", e)
        return {"available": False, "reason": f"追踪服务暂不可用: {e}"}


def sanitize_trace(t: dict, deep: bool = False) -> dict:
    """脱敏：普通用户隐藏 generation 输入输出细节，保留结构与耗时。"""
    def clean(o: dict) -> dict:
        keep = {k: o.get(k) for k in ("id", "name", "type", "startTime", "endTime",
                                      "latency", "level", "statusMessage", "model",
                                      "usage", "parentObservationId", "children")}
        if deep:
            keep["input"] = o.get("input")
            keep["output"] = o.get("output")
            keep["metadata"] = o.get("metadata")
        return keep

    def walk(nodes):
        out = []
        for n in nodes or []:
            c = clean(n)
            c["children"] = walk(n.get("children"))
            out.append(c)
        return out

    if "observation_tree" in t:
        t["observation_tree"] = walk(t["observation_tree"])
    return t
