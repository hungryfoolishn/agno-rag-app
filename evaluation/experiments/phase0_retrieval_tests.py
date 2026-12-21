"""Phase 0 T01-T10 检索能力实验：全部真实调用 WeKnora API。

用法: python3 evaluation/experiments/phase0_retrieval_tests.py
输出: evaluation/reports/phase0_retrieval_results.json
"""
import json
import os
import urllib.request

API = "http://127.0.0.1:8064/api/v1"
# 从 .env 读 key（不落日志）
KEY = ""
for line in open("/data/python/agno-rag-app/.env"):
    if line.startswith("WEKNORA_API_KEY="):
        KEY = line.strip().split("=", 1)[1]
assert KEY, "WEKNORA_API_KEY not found"

KB_MAIN = "aa41de00-84b9-47d6-95e0-7c1128d431ad"   # 测试知识库2（10 份模拟文档）
KB_BROKEN = "41bb0d2c-3a2a-4026-b8a7-6beda450619c"  # 测试知识库（embedding 未绑定）

# 文档 ID 映射（从 API 动态获取）
def get_docs(kb):
    req = urllib.request.Request(
        f"{API}/knowledge-bases/{kb}/knowledge?page_size=50",
        headers={"X-API-Key": KEY, "Content-Type": "application/json"})
    d = json.load(urllib.request.urlopen(req, timeout=30))
    items = d["data"]["data"] if isinstance(d.get("data"), dict) else d.get("data")
    return {k["title"]: k["id"] for k in items or []}

def _jwt():
    import os
    email = os.getenv("WEKNORA_USER_EMAIL", "agno@local.dev")
    password = os.getenv("WEKNORA_USER_PASSWORD", "")
    body = json.dumps({"email": email, "password": password}).encode()
    req = urllib.request.Request(f"{API}/auth/login", data=body,
                                 headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=30))["token"]

DOCS = get_docs(KB_MAIN)
KUNLUN = DOCS["kunlun-db.md"]
STARLINK = DOCS["starlink-gateway.md"]
QILIN = DOCS["qilin-charger.md"]
TAG_DB = "8038b989-be39-4c97-97ea-775fd4eb0924"      # 标签【数据库】

def search(body):
    req = urllib.request.Request(
        f"{API}/knowledge-search",
        data=json.dumps(body).encode(),
        headers={"X-API-Key": KEY, "Content-Type": "application/json"})
    try:
        resp = urllib.request.urlopen(req, timeout=60)
        d = json.load(resp)
    except urllib.error.HTTPError as e:
        return {"http_status": e.code, "error": json.loads(e.read() or b"{}")}
    items = d.get("data")
    if isinstance(items, dict):
        items = items.get("data") or items.get("chunks") or []
    out = []
    for h in items or []:
        out.append({
            "knowledge_id": h.get("knowledge_id"),
            "knowledge_title": h.get("knowledge_title"),
            "chunk_id": h.get("id") or h.get("chunk_id"),
            "score": h.get("score"),
            "content_head": (h.get("content") or "")[:60],
        })
    return {"count": len(out), "results": out[:5], "raw_keys": list((items or [{}])[0].keys()) if items else []}

results = {}

def T(name, desc, body):
    r = search(body)
    ids = [x["knowledge_id"] for x in r.get("results", [])]
    leaks = [i for i in ids if body.get("knowledge_ids") and i not in body["knowledge_ids"]]
    results[name] = {"desc": desc, "request": {k: v for k, v in body.items() if k != "query"} | {"query": body["query"]}, "response": r, "scope_leak": leaks}
    print(f"{name}: count={r.get('count', r.get('http_status'))} leak={leaks} top={[x['knowledge_title'] for x in r.get('results', [])[:3]]}")

Q = "设备的最大吞吐量是多少"
T("T01_full_search", "全库检索", {"query": Q, "knowledge_base_ids": [KB_MAIN], "match_count": 5})
T("T02_single_doc", "指定单个文档", {"query": Q, "knowledge_base_ids": [KB_MAIN], "knowledge_ids": [KUNLUN], "match_count": 5})
T("T03_multi_doc", "指定多个文档", {"query": Q, "knowledge_base_ids": [KB_MAIN], "knowledge_ids": [KUNLUN, STARLINK], "match_count": 5})
T("T04_scope_escape", "限定2文档但问其他文档独有内容", {"query": "麒麟充电桩的最大输出功率是多少", "knowledge_base_ids": [KB_MAIN], "knowledge_ids": [KUNLUN, STARLINK], "match_count": 5})
T("T05_invalid_doc_id", "无效文档ID", {"query": Q, "knowledge_base_ids": [KB_MAIN], "knowledge_ids": ["nonexistent-doc-123"], "match_count": 5})
T("T06_empty_doc_set", "空文档候选集合", {"query": Q, "knowledge_base_ids": [KB_MAIN], "knowledge_ids": [], "match_count": 5})
T("T07_cross_kb_isolation", "跨知识库隔离（未绑定embedding的KB）", {"query": Q, "knowledge_base_ids": [KB_BROKEN], "match_count": 5})
T("T08_tag_plus_doc", "标签+文档同时限定", {"query": Q, "knowledge_base_ids": [KB_MAIN], "knowledge_ids": [KUNLUN, QILIN], "match_count": 5,
  "mentioned_items": [{"id": TAG_DB, "name": "数据库", "type": "tag", "kb_id": KB_MAIN}]})
T("T08b_tag_only", "仅标签限定", {"query": Q, "knowledge_base_ids": [KB_MAIN], "match_count": 5,
  "mentioned_items": [{"id": TAG_DB, "name": "数据库", "type": "tag", "kb_id": KB_MAIN}]})

# T09: 停用文档实验（专用测试文档，不动业务文档）
import time
def upload(fname, content):
    import uuid
    boundary = uuid.uuid4().hex
    payload = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{fname}\"\r\n"
               f"Content-Type: text/markdown\r\n\r\n{content}\r\n"
               f"--{boundary}\r\nContent-Disposition: form-data; name=\"fileName\"\r\n\r\n{fname}\r\n"
               f"--{boundary}--\r\n").encode()
    req = urllib.request.Request(f"{API}/knowledge-bases/{KB_MAIN}/knowledge/file",
        data=payload, headers={"X-API-Key": KEY, "Content-Type": f"multipart/form-data; boundary={boundary}"})
    return json.load(urllib.request.urlopen(req, timeout=60))["data"]["id"]

def api_json(method, url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{API}{url}", data=data, method=method,
        headers={"X-API-Key": KEY, "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=60))

ZZ = upload("zz-disable-test.md", "# 独角兽测试文档\n\n独角兽协议端口号是 65001，仅用于停用行为测试。\n")
time.sleep(12)  # 等解析
k = api_json("GET", f"/knowledge/{ZZ}")["data"]
print("T09 doc parse:", k["parse_status"], "enable:", k["enable_status"])
before = search({"query": "独角兽协议端口号", "knowledge_base_ids": [KB_MAIN], "match_count": 5})
api_json("PUT", f"/knowledge/{ZZ}", {"title": "zz-disable-test.md", "enable_status": "disabled"})
after_scoped = search({"query": "独角兽协议端口号", "knowledge_base_ids": [KB_MAIN], "knowledge_ids": [ZZ], "match_count": 5})
after_full = search({"query": "独角兽协议端口号", "knowledge_base_ids": [KB_MAIN], "match_count": 5})
results["T09_disable"] = {
    "doc_id": ZZ,
    "before_disable": {"count": before.get("count"), "hit": ZZ in [x["knowledge_id"] for x in before.get("results", [])]},
    "after_disable_scoped": after_scoped,
    "after_disable_full": {"count": after_full.get("count"), "hit": ZZ in [x["knowledge_id"] for x in after_full.get("results", [])]},
}
print(f"T09: before hit={results['T09_disable']['before_disable']['hit']}, "
      f"after scoped count={after_scoped.get('count')}, after full hit={results['T09_disable']['after_disable_full']['hit']}")
api_json("DELETE", f"/knowledge/{ZZ}")
print("T09 test doc deleted")

# T10: 结果字段稳定性（连续两次同查询对比 ID）
r1 = search({"query": Q, "knowledge_base_ids": [KB_MAIN], "match_count": 5})
r2 = search({"query": Q, "knowledge_base_ids": [KB_MAIN], "match_count": 5})
ids1 = [x["chunk_id"] for x in r1.get("results", [])]
ids2 = [x["chunk_id"] for x in r2.get("results", [])]
results["T10_stable_ids"] = {"chunk_ids_repeatable": ids1 == ids2, "fields": r1.get("raw_keys")}
print(f"T10: chunk_ids repeatable={ids1 == ids2}, fields={r1.get('raw_keys')}")

os.makedirs("/data/python/agno-rag-app/evaluation/reports", exist_ok=True)
with open("/data/python/agno-rag-app/evaluation/reports/phase0_retrieval_results.json", "w") as f:
    json.dump({"kb_main": KB_MAIN, "docs": DOCS, "tests": results}, f, ensure_ascii=False, indent=2)
print("\nSaved to evaluation/reports/phase0_retrieval_results.json")
