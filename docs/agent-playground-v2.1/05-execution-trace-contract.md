# 05 — Execution Trace Contract（Phase 1）

## 对象分层（不得混同）
AGENT_RUN(1) → GENERATION(N=真实模型调用) / TOOL(N) → RETRIEVAL/EMBEDDING/... 子步骤

## Observation（统一前端契约）
{ observation_id, trace_id, run_id, parent_observation_id, sequence, type: AGENT_RUN|GENERATION|TOOL|RETRIEVAL|EMBEDDING|QUERY_ANALYSIS|WEKNORA_SEARCH|EVIDENCE_ASSEMBLY|ERROR|OTHER,
  status: PENDING|RUNNING|COMPLETED|FAILED|CANCELLED, name, started_at, duration_ms, input, output, metadata, usage, source: LANGFUSE|SSE|LOCAL_SNAPSHOT }

## 数据来源与合并
- SSE 实时事件（run/model/tool started+completed）先显示 RUNNING 节点
- Run 完成后由 Langfuse observation_tree 权威数据补齐 input/output/usage
- 去重键：(source, observation_id) 或 SSE 侧 (type, name, started_at 序列号)；LANGFUSE 到达后替换同序号 SSE 节点，不重复计数

## 时间与 Token
- Run total / TTFT（首个可见 token）/ 单次模型调用耗时 / 工具耗时 分别计算，父子不累加
- usage 以单次模型调用为单位（provider_reported）；缺失记 NOT_AVAILABLE，不伪造 0

## Langfuse type 映射
SPAN→按 name 映射（chat→AGENT_RUN）| GENERATION→GENERATION | TOOL→TOOL | 我们手动埋点的 EMBEDDING→EMBEDDING
