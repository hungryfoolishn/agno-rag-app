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
    def __init__(self, base_url: str, api_key: str, timeout: float = 90.0):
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
        tags: list[dict] | None = None,
    ) -> list[SearchHit]:
        """知识检索（召回 + rerank），返回按相关度排序的片段。

        kb_ids 为空时自动检索当前租户的全部知识库（API 要求至少指定一个）。
        tags: WeKnora mentioned_items 列表 [{id, name, type: "tag", kb_id}]，
        传入时走服务端文档级标签解析（范围限定 + 放宽阈值）。"""
        if not kb_ids:
            kbs = await self.list_knowledge_bases()
            kb_ids = [kb.get("id") for kb in kbs if kb.get("id")]
        body: dict = {"query": query, "match_count": match_count}
        if kb_ids:
            body["knowledge_base_ids"] = kb_ids
        if tags:
            body["mentioned_items"] = tags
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

    # ---------- Document Intelligence 扩展（Phase 2+） ----------

    async def list_knowledge(self, kb_id: str) -> list[dict]:
        """分页拉取知识库全部文档（列表字典）。"""
        out: list[dict] = []
        page, page_size = 1, 100
        for _ in range(100):  # 防御上限
            resp = await self._client.get(
                f"{self.base_url}/knowledge-bases/{kb_id}/knowledge",
                params={"page": page, "page_size": page_size},
            )
            if resp.status_code != 200:
                raise WeKnoraError(f"list knowledge 返回 {resp.status_code}: {resp.text[:200]}")
            data = resp.json().get("data")
            items, total = self._unwrap_page(data)
            out.extend(items)
            if len(out) >= total or not items:
                break
            page += 1
        return out

    @staticmethod
    def _unwrap_page(data) -> tuple[list, int]:
        if isinstance(data, dict):
            return data.get("data") or [], int(data.get("total") or 0)
        return data or [], len(data or [])

    async def get_knowledge(self, knowledge_id: str) -> dict:
        resp = await self._client.get(f"{self.base_url}/knowledge/{knowledge_id}")
        if resp.status_code != 200:
            raise WeKnoraError(f"get knowledge {knowledge_id}: {resp.status_code}")
        return resp.json().get("data") or {}

    async def get_chunks(self, knowledge_id: str) -> list[dict]:
        resp = await self._client.get(f"{self.base_url}/chunks/{knowledge_id}",
                                      params={"page": 1, "page_size": 200})
        if resp.status_code != 200:
            raise WeKnoraError(f"chunks {knowledge_id}: {resp.status_code}")
        data = resp.json().get("data")
        items, _ = self._unwrap_page(data)
        return items

    async def list_knowledge_bases_detailed(self) -> list[dict]:
        resp = await self._client.get(f"{self.base_url}/knowledge-bases")
        if resp.status_code != 200:
            raise WeKnoraError(f"list kbs: {resp.status_code}")
        data = resp.json().get("data")
        items, _ = self._unwrap_page(data)
        return items

    async def list_tags(self, kb_id: str) -> list[dict]:
        resp = await self._client.get(f"{self.base_url}/knowledge-bases/{kb_id}/tags")
        if resp.status_code != 200:
            raise WeKnoraError(f"list tags: {resp.status_code}")
        data = resp.json().get("data")
        items, _ = self._unwrap_page(data)
        return items

    async def hybrid_search(
        self,
        kb_id: str,
        query: str,
        knowledge_ids: list[str] | None = None,
        match_count: int = 5,
        disable_vector_match: bool = False,
        disable_keywords_match: bool = False,
    ) -> list[dict]:
        """真实文档范围检索（服务端强制 knowledge_ids）。"""
        body: dict = {"query_text": query, "match_count": match_count}
        if knowledge_ids:
            body["knowledge_ids"] = knowledge_ids
        if disable_vector_match:
            body["disable_vector_match"] = True
        if disable_keywords_match:
            body["disable_keywords_match"] = True
        try:
            resp = await self._client.post(
                f"{self.base_url}/knowledge-bases/{kb_id}/hybrid-search", json=body)
        except httpx.HTTPError as e:
            raise WeKnoraError(f"WeKnora hybrid-search 失败: {e}") from e
        if resp.status_code != 200:
            raise WeKnoraError(f"hybrid-search 返回 {resp.status_code}: {resp.text[:200]}")
        return resp.json().get("data") or []
