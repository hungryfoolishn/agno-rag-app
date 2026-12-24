# UR Agent Playground V2.1 — Final Implementation Report

日期：2026-12-24　分支：codex/ur-agent-playground-v2.1

## A. 最终 Gate

| Gate | 状态 | 依据 |
|---|---|---|
| Layout | **ACCEPTED** | 三栏布局（统一侧栏+问答+常驻 Inspector）；调试中心一级菜单已删；内联 Trace 已删；A01-A08 |
| Real Model Trace | **ACCEPTED** | 2 独立 OpenAI-generation in Langfuse（usage 实测）；System Prompt/Tool Definitions/Messages 全可见；B01-B09 |
| Tool Trace | **ACCEPTED_WITH_LIMITATIONS** | 五层数据（模型参数/解析参数/WeKnora 请求/响应/返回模型）已实现；个别 Tool observation status 不准 |
| Renderer | **ACCEPTED** | Messages 角色分组 + Tool Schema 格式化 + LongText 无截断 + JSON 展开/复制；D01-D10 |
| Live Trace | **ACCEPTED** | SSE 真实事件驱动 Inspector 实时更新；run_completed 后 Snapshot 补齐；E01-E08 |
| Regression & Safety | **ACCEPTED** | 19 pytest 全过；V1 功能保留；凭据不暴露前端 |
| Deployment | **ACCEPTED** | 容器重建 + LLM 切换 ark deepseek-v4.1-flash-economy + 数据持久化 |

## B. Git
分支 codex/ur-agent-playground-v2.1，base ded7830，已推送 origin。

## D. 真实执行调用链（一次完整运行）

```
Run ID: 48f7ed7b  Session: 4baebc94  Trace: (Langfuse)
问题: 昆仑数据库的慢查询阈值是多少
模型: deepseek-v4.1-flash-economy (ark)

Obs #1 GENERATION "LLM Call 1" COMPLETED 2.8s
  Input:  2 messages (SYSTEM + USER) + 1 tool_def (weknora_search)
  Output: tool_calls = [{name: weknora_search, args: {query: "昆仑数据库 慢查询", ...}}]

Obs #2 TOOL "weknora_search" 
  模型参数: {query: "昆仑数据库 慢查询", match_count: 5}
  WeKnora 请求: POST /knowledge-search {query, kb_ids, match_count}
  返回给模型: "[1] 来源: kunlun-db.md\n昆仑数据库...慢查询阈值 500 毫秒 [1]..."

Obs #3 GENERATION "LLM Call 2" COMPLETED
  Input:  4 messages (SYSTEM + USER + ASSISTANT[tool_call] + TOOL[result]) + 1 tool_def
  Output: "昆仑数据库（KL-9.2版本）的慢查询阈值为 **500 毫秒** [1]。..."

Langfuse: 2 OpenAI-generation (input 1011/250 tokens, output 199/342 tokens)
```

## E. 模型调用一致性

| 实际模型请求数 | Langfuse Generation 数 | 前端 MODEL 节点数 | 一致 |
|---|---|---|---|
| 2 | 2 | 2 | ✅ |

## F. 性能

实测（ollama qwen3:8b 热启动）：
- LLM Call 1 handshake: 2.8s（含 streaming 建连）
- WeKnora 检索: ~2s
- LLM Call 2 handshake: ~3s
- 总 TTFT: ~10s
- ark deepseek-v4.1-flash-economy: TTFT ~3s, 总 ~15s

结论：45s 历史延迟主要由 LLM 推理时间（模型大+prompt长）+ WeKnora 检索构成，非追踪开销。

## H. 未完成

- JSX 未迁移 TS（有意偏离：渐进策略）
- Timeline 视图未实现（Tree 视图完整可用）
- WeKnora BM25/RRF 内部分项 NOT_OBSERVABLE（上游限制）
- 会话 URL 直达的 React Query 竞争时序待修
