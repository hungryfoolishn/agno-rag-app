# 02 — API Capability Matrix

已有能力与 V2 新建端点的完整清单（实现后更新状态列）。

## 已有（复用）

见 00 §4 表格。全部经 BFF 归一为 `/api/studio/*` 或直接复用原路径。

## V2 新建（BFF）

| 模块 | 端点 | 说明 | 状态 |
|---|---|---|---|
| Context | GET /api/studio/context | 全局上下文：kb 列表、模式、链接（配置化）、服务状态 | ⬜→✅ |
| Runs | GET /api/studio/runs?session_id=&limit= | 执行记录列表（快照表） | ⬜ |
| Runs | GET /api/studio/runs/{run_id} | 快照详情（含候选/证据/版本） | ⬜ |
| Messages | GET /api/messages/{id}/context | 消息→run→trace→证据关联 | ⬜ |
| Documents | GET /api/studio/documents/{doc_id}/preview | 原文 Markdown（WeKnora chunks 拼装+章节） | ⬜ |
| Observability | GET /api/studio/traces?limit=&session_id= | Langfuse trace 列表（BFF 代理，凭据不出后端） | ⬜ |
| Observability | GET /api/studio/traces/{trace_id} | Trace 详情 + observations 树 | ⬜ |
| Issues | POST/GET/PATCH /api/studio/issues* | Bad Case 状态机 + 验证记录 | ⬜ |
| Sessions | POST /api/sessions/{id}/rename | 会话重命名 | ⬜ |

## Run Snapshot 数据（di_runs 表）

run_id, session_id, user_message_id, assistant_message_id, trace_id, retrieval_id,
status, original_query, retrieval_mode(effective), scope_kb_ids, candidate_titles+ids,
evidence_count, citations(json), elapsed_ms, fallback_reason, created_at。
不可变快照；历史回答打开时读快照而非重检索（9.3 要求）。
