"""WeKnora 检索 API 客户端。

检索端点: POST {base_url}/knowledge-search
鉴权: X-API-Key 请求头（租户 API key）
"""
import logging
from dataclasses import dataclass

import httpx

logger = logging.getLogger(__name__)


@dataclass
class SearchHit:
    content: str
    score: float
    knowledge_title: str
    knowledge_id: str
    chunk_id: str
    knowledge_base_id: str


class WeKnoraError(Exception):
    pass


class WeKnoraClient:
    def __init__(self, base_url: str, api_key: str, timeout: float = 30.0):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self._client = httpx.AsyncClient(
            timeout=timeout,
            headers={"X-API-Key": api_key, "Content-Type": "application/json"},
        )

    async def list_knowledge_bases(self) -> list[dict]:
        try:
            resp = await self._client.get(f"{self.base_url}/knowledge-bases")
        except httpx.HTTPError as e:
            raise WeKnoraError(f"WeKnora 请求失败: {e}") from e
        if resp.status_code != 200:
            raise WeKnoraError(f"WeKnora 返回 {resp.status_code}: {resp.text[:200]}")
        data = resp.json().get("data")
        return data if isinstance(data, list) else []

    async def search(
        self,
        query: str,
        kb_ids: list[str] | None = None,
        match_count: int = 5,
    ) -> list[SearchHit]:
        """全库知识检索（召回 + rerank），返回按相关度排序的片段。

        kb_ids 为空时自动检索当前租户的全部知识库（API 要求至少指定一个）。"""
        if not kb_ids:
            kbs = await self.list_knowledge_bases()
            kb_ids = [kb.get("id") for kb in kbs if kb.get("id")]
        body: dict = {"query": query, "match_count": match_count}
        if kb_ids:
            body["knowledge_base_ids"] = kb_ids
        try:
            resp = await self._client.post(f"{self.base_url}/knowledge-search", json=body)
        except httpx.HTTPError as e:
            raise WeKnoraError(f"WeKnora 请求失败: {e}") from e
        if resp.status_code == 401:
            raise WeKnoraError("WeKnora API key 无效（401）")
        if resp.status_code != 200:
            raise WeKnoraError(f"WeKnora 返回 {resp.status_code}: {resp.text[:200]}")
        return self._parse(resp.json())

    @staticmethod
    def _parse(payload) -> list[SearchHit]:
        # 兼容 {success, data: [...]} 与直接返回数组两种形式
        items = payload.get("data") if isinstance(payload, dict) else payload
        if not isinstance(items, list):
            items = []
        hits = []
        for it in items:
            if not isinstance(it, dict):
                continue
            content = (it.get("content") or "").strip()
            if not content:
                continue
            hits.append(
                SearchHit(
                    content=content,
                    score=float(it.get("score") or it.get("similarity") or 0.0),
                    knowledge_title=it.get("knowledge_title") or it.get("knowledge_name") or "未知来源",
                    knowledge_id=it.get("knowledge_id") or "",
                    chunk_id=it.get("id") or "",
                    knowledge_base_id=it.get("knowledge_base_id") or "",
                )
            )
        return hits

    async def aclose(self):
        await self._client.aclose()
