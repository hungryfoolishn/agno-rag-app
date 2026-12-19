import pytest

from app.weknora_client import WeKnoraClient, SearchHit


def test_parse_dict_payload():
    payload = {
        "success": True,
        "data": [
            {"content": "片段一", "score": 0.92, "knowledge_title": "文档A", "knowledge_id": "k1", "id": "c1", "knowledge_base_id": "kb1"},
            {"content": "", "score": 0.1},  # 空内容应被过滤
        ],
    }
    hits = WeKnoraClient._parse(payload)
    assert len(hits) == 1
    assert isinstance(hits[0], SearchHit)
    assert hits[0].knowledge_title == "文档A"
    assert hits[0].score == 0.92


def test_parse_list_payload():
    hits = WeKnoraClient._parse([{"content": "x", "score": 0.5, "knowledge_title": "t", "id": "c"}])
    assert len(hits) == 1 and hits[0].chunk_id == "c"


def test_parse_bad_payload():
    assert WeKnoraClient._parse(None) == []
    assert WeKnoraClient._parse({"data": "not-a-list"}) == []


@pytest.mark.asyncio
async def test_search_http_error(monkeypatch):
    import httpx

    client = WeKnoraClient("http://localhost:1/api/v1", "key", timeout=1.0)
    with pytest.raises(Exception):
        await client.search("q")
    await client.aclose()
