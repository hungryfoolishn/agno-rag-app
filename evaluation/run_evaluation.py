"""E01-E07 对照实验：全部真实调用部署中的检索 API。

用法: python3 evaluation/run_evaluation.py [--split dev|maint|held|all]
输出: evaluation/reports/experiments.json + experiments.md
"""
import argparse
import json
import statistics
import time
import urllib.request
from pathlib import Path

API = "http://127.0.0.1:8061/api/di/retrieval/search"
HERE = Path(__file__).parent
DATASET = json.load(open(HERE / "datasets" / "golden_v1.json"))
KB = DATASET["kb"]

EXPERIMENTS = [
    ("E01", "Native WeKnora Retrieval", {"mode": "native"}),
    ("E02", "Tag Scoped Retrieval", {"mode": "tag_scoped"}),
    ("E03", "Document Business Keyword Retrieval", {"mode": "profile_scoped", "channels": ["keyword"]}),
    ("E04", "Entity + Alias Retrieval", {"mode": "profile_scoped", "channels": ["entity"]}),
    ("E05", "Example Question Retrieval", {"mode": "profile_scoped", "channels": ["example_question"]}),
    ("E06", "Complete Document Profile Retrieval", {"mode": "profile_scoped"}),
    ("E07", "Document Profile Augmented Retrieval", {"mode": "profile_augmented"}),
]


def search(body):
    r = urllib.request.Request(API, data=json.dumps(body).encode(),
                               headers={"Content-Type": "application/json"})
    t0 = time.time()
    resp = json.load(urllib.request.urlopen(r, timeout=180))
    return resp, (time.time() - t0) * 1000


def doc_hit(candidates, relevant_ids):
    for c in candidates:
        if c["knowledge_id"] in relevant_ids:
            return c["rank"]
    return None


def run_experiment(exp_id, exp_name, params, cases):
    rows = []
    for case in cases:
        relevant_titles = case.get("relevant") or []
        body = {"query": case["query"], "kb_ids": [KB], "top_k": 5, **params}
        try:
            r, ms = search(body)
        except Exception as e:
            rows.append({"case": case["case_id"], "error": str(e)[:120]})
            continue
        cands = r["plan"]["candidates"]
        if not cands and r.get("evidences"):
            # native/tag_scoped：按证据首次出现顺序推导文档排名
            seen_order = []
            for ev in r["evidences"]:
                if ev["knowledge_id"] not in seen_order:
                    seen_order.append(ev["knowledge_id"])
            title_by_id = {d["knowledge_id"]: d["title"] for d in DOC_INDEX}
            cands = [{"knowledge_id": kid,
                      "title": title_by_id.get(kid, kid),
                      "rank": i + 1} for i, kid in enumerate(seen_order)]
        # 文档 ID 映射：title -> knowledge_id 由 API 返回的 title 判定
        relevant_ids = set()
        title2id = {}
        for d in DOC_INDEX:
            title2id[d["title"]] = d["knowledge_id"]
        for t in relevant_titles:
            if t in title2id:
                relevant_ids.add(title2id[t])
        rank = doc_hit(cands, relevant_ids) if relevant_ids else None
        forbidden = case.get("forbidden") or []
        forbidden_ids = {title2id.get(t) for t in forbidden} - {None}
        fb_hits = [c["title"] for c in cands if c["knowledge_id"] in forbidden_ids]
        # 记录完整候选供指标复算
        full_cands = [{"title": c["title"], "rank": c["rank"], "id": c["knowledge_id"]} for c in cands]

        # 无答案判定：预期 NO_ANSWER 时，不应有 ≥0.005 的强候选
        if case["expected_action"] == "NO_ANSWER":
            strong = [c for c in cands if len(c.get("channel_ranks") or {}) >= 2 or c.get("score", 0) >= 0.006]
            action_ok = not strong and fb_hits == []
        elif case["expected_action"] == "ANSWER_MULTI":
            hits = {c["title"] for c in cands if c["knowledge_id"] in relevant_ids}
            action_ok = len(hits) >= min(2, len(relevant_ids))
        elif case["expected_action"] == "NEED_CLARIFICATION":
            action_ok = r["status"] in ("NEED_CLARIFICATION", "AMBIGUOUS") or len(cands) >= 2
        else:
            action_ok = rank is not None and fb_hits == []

        # 违规判定：forbidden 排名先于 best relevant（错误文档挤占正确答案）
        best_rel_rank = min((c["rank"] for c in cands if c["knowledge_id"] in relevant_ids), default=None)
        best_fb_rank = min((c["rank"] for c in cands if c["knowledge_id"] in forbidden_ids), default=None)
        squeezed = bool(best_fb_rank and (best_rel_rank is None or best_fb_rank < best_rel_rank))
        rows.append({
            "case": case["case_id"], "cat": case["cat"], "split": case["split"],
            "status": r["status"], "latency_ms": round(ms, 1),
            "doc_rank": rank, "n_cands": len(cands),
            "forbidden_hit": fb_hits or None,
            "squeezed_violation": squeezed,
            "candidates": full_cands[:5],
            "action_ok": action_ok,
            "effective_mode": r["plan"]["effective_mode"],
            "top1": cands[0]["title"] if cands else None,
        })
    return rows


def metrics(rows):
    """有答案样本（expected ANSWER*/NEED_CLARIFICATION 且 relevant 非空）计算文档级指标。"""
    answered = [x for x in rows if x.get("doc_rank") is not None or not x.get("error")]
    rel_rows = [x for x in rows if x.get("doc_rank") is not None or x.get("n_cands") is not None]
    with_rel = [x for x in rows if "error" not in x
                and CASE_BY_ID.get(x.get("case"), {}).get("relevant")]
    n = len(with_rel)
    if n == 0:
        return {}
    ranks = [x["doc_rank"] for x in with_rel if x.get("doc_rank")]
    mrr = statistics.mean([1.0 / r for r in ranks]) if ranks else 0.0
    return {
        "n_with_relevant": n,
        "doc_hit@1": sum(1 for x in with_rel if x["doc_rank"] == 1) / n,
        "doc_hit@3": sum(1 for x in with_rel if x["doc_rank"] and x["doc_rank"] <= 3) / n,
        "doc_hit@5": sum(1 for x in with_rel if x["doc_rank"]) / n,
        "doc_mrr": round(mrr, 3),
        "action_acc": sum(1 for x in with_rel if x["action_ok"]) / n,
        "forbidden_violations": sum(1 for x in rows if x.get("squeezed_violation")),
        "p50_ms": round(statistics.median([x["latency_ms"] for x in rows if x.get("latency_ms")]), 0),
        "p95_ms": round(sorted(x["latency_ms"] for x in rows if x.get("latency_ms"))[int(0.95 * len(rows)) - 1], 0) if rows else 0,
    }


DOC_INDEX = []
CASE_BY_ID = {}


def main():
    global CASE_BY_ID, DOC_INDEX
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="all")
    parser.add_argument("--only", default="", help="逗号分隔实验ID，如 E01,E02")
    args = parser.parse_args()

    # 文档索引（title -> knowledge_id）
    docs = json.load(urllib.request.urlopen("http://127.0.0.1:8061/api/di/documents", timeout=30))
    DOC_INDEX = docs
    CASE_BY_ID = {c["case_id"]: c for c in DATASET["cases"]}

    cases = DATASET["cases"]
    if args.split != "all":
        cases = [c for c in cases if c["split"] == args.split]

    only = {x.strip().upper() for x in args.only.split(",") if x.strip()}
    report = {}
    for exp_id, exp_name, params in EXPERIMENTS:
        if only and exp_id not in only:
            continue
        t0 = time.time()
        rows = run_experiment(exp_id, exp_name, params, cases)
        m = metrics(rows)
        report[exp_id] = {"name": exp_name, "params": params, "metrics": m,
                          "rows": rows, "wall_s": round(time.time() - t0, 1)}
        print(f"{exp_id} {exp_name}: hit@3={m.get('doc_hit@3')} mrr={m.get('doc_mrr')} "
              f"action={m.get('action_acc')} viol={m.get('forbidden_violations')} "
              f"p50={m.get('p50_ms')}ms p95={m.get('p95_ms')}ms")

    out = HERE / "reports"
    out.mkdir(exist_ok=True)
    json.dump(report, open(out / "experiments.json", "w"), ensure_ascii=False, indent=1)

    lines = ["# E01–E07 对照实验结果（真实 API）", "",
             f"样本: {len(cases)} 条（split={args.split}）· embedding bge-m3 · LLM 不参与检索", ""]
    lines.append("| 实验 | Hit@1 | Hit@3 | Hit@5 | MRR | Action准确率 | 越权 | P50 | P95 |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for exp_id, exp_name, _ in EXPERIMENTS:
        m = report[exp_id]["metrics"]
        lines.append(f"| {exp_id} {exp_name} | {m.get('doc_hit@1',0):.0%} | {m.get('doc_hit@3',0):.0%} | "
                     f"{m.get('doc_hit@5',0):.0%} | {m.get('doc_mrr')} | {m.get('action_acc',0):.0%} | "
                     f"{m.get('forbidden_violations',0)} | {m.get('p50_ms')}ms | {m.get('p95_ms')}ms |")
    (out / "experiments.md").write_text("\n".join(lines), encoding="utf-8")
    print("\nSaved:", out / "experiments.md")


if __name__ == "__main__":
    main()
