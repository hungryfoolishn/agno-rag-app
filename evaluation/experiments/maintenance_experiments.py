"""业务自维护验证实验（14.5）：实验一~八。全部通过 Studio API 操作，验证：
业务人员无需改代码/改 Prompt/重建镜像/重新部署/手工改库 即可改善检索。

前置：评估实验已跑完（本脚本会修改已发布数据）。
输出: evaluation/reports/maintenance_experiments.md
"""
import json
import time
import urllib.request
from pathlib import Path

API = "http://127.0.0.1:8061/api/di"
TOKEN = [l.strip().split("=", 1)[1] for l in open("/data/python/agno-rag-app/.env")
         if l.startswith("DI_ADMIN_TOKEN=")][0]
KB = "aa41de00-84b9-47d6-95e0-7c1128d431ad"
HERE = Path(__file__).parent
REPORT = HERE.parent / "reports" / "maintenance_experiments.md"


def req(method, path, body=None):
    r = urllib.request.Request(f"{API}{path}",
                               data=json.dumps(body).encode() if body is not None else None,
                               method=method,
                               headers={"X-DI-Token": TOKEN, "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=300))


def search(query, mode="profile_scoped", top_k=5, **kw):
    body = {"query": query, "mode": mode, "top_k": top_k, "kb_ids": [KB], **kw}
    return req("POST", "/retrieval/search", body)


def doc_id_by_title(title):
    for d in req("GET", "/documents"):
        if d["title"] == title:
            return d["document_id"]
    raise LookupError(title)


def top_titles(r, n=3):
    return [c["title"] for c in r["plan"]["candidates"][:n]]


results = []


def record(exp, steps):
    results.append({"exp": exp, "steps": steps})
    print(f"\n=== {exp} ===")
    for s in steps:
        print(" ", s)


# ---------- 实验一：新增别名改善检索 ----------
def exp1_alias():
    steps = []
    # Step 1-2: 未配置的别名（官方文档用「白泽」，业务里大家叫它"小白同学"）
    q = "小白同学怎么创建工单"
    before = search(q)
    steps.append(f"维护前检索「{q}」: top={top_titles(before)} hit_baize={'baize-ai.md' in str(top_titles(before))}")
    # Step 3-4: 通过 API（等同前端操作）新增别名并保存草稿
    did = doc_id_by_title("baize-ai.md")
    prof = req("GET", f"/profiles/{did}")
    entities = prof.get("entities") or []
    if not any(e.get("name") == "白泽AI助手" for e in entities):
        entities.append({"name": "白泽AI助手", "aliases": ["小白同学"]})
    else:
        for e in entities:
            if e.get("name") == "白泽AI助手" and "小白同学" not in (e.get("aliases") or []):
                e["aliases"] = (e.get("aliases") or []) + ["小白同学"]
    saved = req("PUT", f"/profiles/{did}",
                {"profile": {"document_id": did, "identity": prof["identity"],
                             "title": prof["title"], "category_id": prof.get("category_id"),
                             "document_type": prof.get("document_type", ""), "tags": prof.get("tags") or [],
                             "entities": entities, "keywords": prof.get("keywords") or [],
                             "summary": prof["summary"], "status": "DRAFT"}})
    # Step 5: 正式检索不受草稿影响
    during = search(q)
    during_hit = "baize-ai.md" in str(top_titles(during))
    steps.append(f"草稿保存后正式检索仍不受影响: hit={during_hit}（应与维护前一致）")
    # Step 6: 草稿预览生效
    preview = search(q, draft_preview=True)
    steps.append(f"草稿预览: top={top_titles(preview)} hit_baize={'baize-ai.md' in str(top_titles(preview))}")
    # Step 7: 发布
    req("POST", f"/profiles/{did}/publish", {"base_updated_at": saved["base_updated_at"]})
    time.sleep(1)
    # Step 8: 重新检索原始问题 + 相关问题
    after = search(q)
    after2 = search("白泽AI助手创建工单准确率是多少")
    hit = "baize-ai.md" in str(top_titles(after))
    steps.append(f"发布后重新检索: top={top_titles(after)} hit_baize={hit}")
    steps.append(f"相关问题「白泽AI助手创建工单准确率」: top={top_titles(after2)}")
    # Step 10: 其他产品无误匹配
    other = search("昆仑DB怎么处理脑裂")
    steps.append(f"回归检查其他产品: top={top_titles(other)}（应仍为 kunlun-db）")
    record("实验一：新增别名改善检索", steps)


# ---------- 实验二：新增业务关键词 ----------
def exp2_keyword():
    steps = []
    q = "日志平台磁盘水位告警处理"
    before = search(q)
    steps.append(f"维护前: top={top_titles(before)} hit={'zhulong-log.md' in str(top_titles(before))}")
    did = doc_id_by_title("zhulong-log.md")
    prof = req("GET", f"/profiles/{did}")
    kws = [k for k in (prof.get("keywords") or []) if k.get("text") != "磁盘水位"]
    kws.append({"text": "磁盘水位", "source": "MANUAL", "review_status": "CONFIRMED", "weight": 0.8})
    saved = req("PUT", f"/profiles/{did}", {"profile": {
        "document_id": did, "identity": prof["identity"], "title": prof["title"],
        "category_id": prof.get("category_id"), "document_type": prof.get("document_type", ""),
        "tags": prof.get("tags") or [], "entities": prof.get("entities") or [],
        "keywords": kws, "summary": prof["summary"], "status": "DRAFT"}})
    req("POST", f"/profiles/{did}/publish", {"base_updated_at": saved["base_updated_at"]})
    after = search(q)
    steps.append(f"发布后: top={top_titles(after)} hit={'zhulong-log.md' in str(top_titles(after))}")
    record("实验二：新增业务关键词", steps)


# ---------- 实验三：新增典型问题 ----------
def exp3_question():
    steps = []
    q = "防火墙特征库多久更新一次"
    before = search(q)
    steps.append(f"维护前: top={top_titles(before)}")
    did = doc_id_by_title("zhuque-firewall.md")
    qid = req("POST", f"/documents/{did}/questions", {"question": {
        "document_id": did, "question": "朱雀防火墙特征库多久更新一次",
        "source": "MANUAL", "review_status": "CONFIRMED"}})["id"]
    req("POST", "/questions/batch-enable", {"ids": [qid], "enabled": True})
    # 重建问题索引
    prof = req("GET", f"/profiles/{did}")
    ids = (prof.get("example_question_ids") or []) + [qid]
    saved = req("PUT", f"/profiles/{did}", {"profile": {
        "document_id": did, "identity": prof["identity"], "title": prof["title"],
        "category_id": prof.get("category_id"), "document_type": prof.get("document_type", ""),
        "tags": prof.get("tags") or [], "entities": prof.get("entities") or [],
        "keywords": prof.get("keywords") or [], "summary": prof["summary"],
        "status": "DRAFT", "example_question_ids": ids}})
    req("POST", f"/profiles/{did}/publish", {"base_updated_at": saved["base_updated_at"]})
    req("POST", "/index/build")
    after = search(q)
    steps.append(f"发布+索引后: top={top_titles(after)} hit={'zhuque-firewall.md' in str(top_titles(after))}")
    record("实验三：新增典型问题", steps)


# ---------- 实验四：修改摘要与分类 ----------
def exp4_summary_category():
    steps = []
    did = doc_id_by_title("tengshe-dashboard.md")
    prof = req("GET", f"/profiles/{did}")
    cats = req("GET", "/categories")
    if not cats:
        cat = req("POST", "/categories", {"category": {"name": "可视化产品"}})
        cat_id = cat["id"]
    else:
        cat_id = cats[0]["id"]
    new_summary = prof["summary"] + " 本产品主要服务企业实时经营监控场景。"
    saved = req("PUT", f"/profiles/{did}", {"profile": {
        "document_id": did, "identity": prof["identity"], "title": prof["title"],
        "category_id": cat_id, "document_type": prof.get("document_type", ""),
        "tags": prof.get("tags") or [], "entities": prof.get("entities") or [],
        "keywords": prof.get("keywords") or [], "summary": new_summary, "status": "DRAFT"}})
    req("POST", f"/profiles/{did}/publish", {"base_updated_at": saved["base_updated_at"]})
    req("POST", "/index/build")
    after = search("企业实时经营监控大屏")
    steps.append(f"摘要/分类更新后: top={top_titles(after)} hit={'tengshe-dashboard.md' in str(top_titles(after))}")
    record("实验四：修改文档摘要及业务分类", steps)


# ---------- 实验五：版本回滚 ----------
def exp5_rollback():
    steps = []
    did = doc_id_by_title("tengshe-dashboard.md")
    versions = req("GET", f"/profiles/{did}/versions")
    steps.append("当前版本链: " + str([f"v{v['version_no']}({v['status']})" for v in versions]))
    target = versions[-2]["version_no"]  # 回滚到上一个发布版
    rb = req("POST", f"/profiles/{did}/rollback", {"target_version_no": target})
    steps.append(f"回滚到 v{target} → 新版本 v{rb['version_no']}")
    req("POST", "/index/build")
    after = req("GET", f"/profiles/{did}")
    steps.append(f"回滚后摘要恢复: {'本产品主要服务企业实时经营监控场景' not in after['summary']}")
    record("实验五：回滚已发布版本", steps)


# ---------- 实验六：原文变化后的描述失效 ----------
def exp6_source_change():
    steps = []
    # 直接对 zhuque 文档触发 WeKnora 重传同 hash 不可行；改用最接近真实的场景：
    # 通过 WeKnora API 对原文档 reparse（内容未变），验证 revision 不变时不受影响；
    # 再删除一个专用文档，验证 missing_since → DELETED → 退出检索。
    did = doc_id_by_title("xuanwu-access.md")
    prof = req("GET", f"/profiles/{did}")
    steps.append(f"维护前 source_status={prof.get('source_status')}")
    # 专用删除实验文档
    import uuid
    WAPI = "http://127.0.0.1:8064/api/v1"
    KEY = [l.strip().split("=", 1)[1] for l in open("/data/python/agno-rag-app/.env")
           if l.startswith("WEKNORA_API_KEY=")][0]
    boundary = uuid.uuid4().hex
    content = "# 白鹿测试文档\n\n白鹿协议端口号是 65002，仅用于失效行为测试。\n"
    payload = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"zz-del-test.md\"\r\n"
               f"Content-Type: text/markdown\r\n\r\n{content}\r\n"
               f"--{boundary}\r\nContent-Disposition: form-data; name=\"fileName\"\r\n\r\nzz-del-test.md\r\n"
               f"--{boundary}--\r\n").encode()
    r = urllib.request.Request(f"{WAPI}/knowledge-bases/{KB}/knowledge/file", data=payload,
                               headers={"X-API-Key": KEY, "Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        zz_kid = json.load(urllib.request.urlopen(r, timeout=60))["data"]["id"]  # WeKnora knowledge_id
    except urllib.error.HTTPError as e:
        if e.code != 409:
            raise
        # 已存在（上轮实验残留）：复用
        docs_wk = json.load(urllib.request.urlopen(urllib.request.Request(
            f"{WAPI}/knowledge-bases/{KB}/knowledge?page_size=50", headers={"X-API-Key": KEY}), timeout=60))
        items = docs_wk["data"]["data"] if isinstance(docs_wk.get("data"), dict) else docs_wk["data"]
        zz_kid = next(k["id"] for k in items if k["title"] == "zz-del-test.md")
    time.sleep(15)
    req("POST", "/sync")
    zz_id = None
    for d in req("GET", "/documents"):
        if d["title"] == "zz-del-test.md":
            zz_id = d["document_id"]
    # 建立并发布 profile，确认可检索
    sug = req("POST", "/enrichment/generate", {"document_id": zz_id})
    saved = req("PUT", f"/profiles/{zz_id}", {"profile": {
        "document_id": zz_id, "identity": {"knowledge_base_id": KB, "knowledge_id": zz_id},
        "title": "zz-del-test.md", "summary": sug.get("summary") or "白鹿协议测试文档摘要",
        "keywords": [{"text": "白鹿协议", "source": "MANUAL", "review_status": "CONFIRMED", "weight": 0.8}],
        "status": "DRAFT"}})
    req("POST", f"/profiles/{zz_id}/publish", {"base_updated_at": saved["base_updated_at"]})
    before = search("白鹿协议端口号")
    steps.append(f"删除前检索: top={top_titles(before)} hit={'zz-del-test.md' in str(top_titles(before))}")
    # 删除 WeKnora 文档 → 同步 → 标记消失
    r = urllib.request.Request(f"{WAPI}/knowledge/{zz_kid}", method="DELETE",
                               headers={"X-API-Key": KEY})
    urllib.request.urlopen(r, timeout=60)
    time.sleep(12)
    req("POST", "/sync")
    prof_after = req("GET", f"/profiles/{zz_id}")
    steps.append(f"删除后 source_status={prof_after.get('source_status')}（应为 DELETED）")
    after = search("白鹿协议端口号")
    hit = "zz-del-test.md" in str(top_titles(after))
    strong = any(len(c.get("channel_ranks") or {}) >= 2 and c["title"] == "zz-del-test.md"
                 for c in after["plan"]["candidates"])
    steps.append(f"删除后仍出现在候选: {hit}；多通道强命中: {strong}（应为 False）")
    record("实验六：原文删除后的描述失效", steps)


# ---------- 实验七：相同关键词不同产品干扰 ----------
def exp7_interference():
    steps = []
    # 两个产品都有"吞吐量"关键词；实体应约束范围
    r1 = search("朱雀的吞吐量")
    r2 = search("星链网关的吞吐量")
    steps.append(f"「朱雀的吞吐量」: top={top_titles(r1)}")
    steps.append(f"「星链网关的吞吐量」: top={top_titles(r2)}")
    ok = ("zhuque-firewall.md" == (r1["plan"]["candidates"][0]["title"] if r1["plan"]["candidates"] else None)
          and "starlink-gateway.md" == (r2["plan"]["candidates"][0]["title"] if r2["plan"]["candidates"] else None))
    steps.append(f"实体约束下无互相干扰: {ok}")
    record("实验七：相同关键词但不同产品的干扰测试", steps)


# ---------- 实验八：无明确实体时的歧义处理 ----------
def exp8_clarification():
    steps = []
    r = search("智能产品响应最快的响应延迟是多少")
    steps.append(f"status={r['status']} ambiguous={r['plan']['ambiguous_entities']} "
                 f"top={top_titles(r)}")
    record("实验八：无明确产品实体时的追问", steps)


if __name__ == "__main__":
    exp1_alias()
    exp2_keyword()
    exp3_question()
    exp4_summary_category()
    exp5_rollback()
    exp6_source_change()
    exp7_interference()
    exp8_clarification()
    REPORT.write_text(
        "# 业务自维护实验报告（实验一~八）\n\n"
        + "\n\n".join(f"## {x['exp']}\n" + "\n".join(f"- {s}" for s in x["steps"]) for x in results),
        encoding="utf-8")
    print("\nSaved:", REPORT)
