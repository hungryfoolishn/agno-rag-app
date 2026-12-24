# 00 — Existing Architecture & Trace Audit（Phase 0，2026-12-24）

## 基线
分支 codex/ur-intelligence-studio-v2 @ ded7830 → 新分支 codex/ur-agent-playground-v2.1（已建）。工作区干净。

## 安装版本（实测）
agno 3.3.4 · openai 3.73.0 · langfuse 5.3.0 · httpx 0.29.0 · OTel api 1.46.2 · Python 3.12

## Agno 模型执行路径（读安装源码 .venv/.../agno/models/openai/chat.py）
- `OpenAIChat.get_async_client()`：`AsyncOpenAIClient(**client_params)` 缓存实例 → **可覆写注入 Langfuse drop-in 客户端**
- 非流式 `ainvoke(messages, assistant_message, response_format, tools, tool_choice, ...)` → `client.chat.completions.create(model, messages=_format_all_messages(...), **get_request_params(...))`
- 流式 `ainvoke_stream(...)` 同参数返回 async iterator（增量组装在 agno 内部）
- A. Provider 调用入口 = get_async_client().chat.completions.create；B/E. messages=_format_all_messages；D. get_request_params；F/J. 响应解析在 ainvoke/ainvoke_stream 内（assistant_message.metrics 计时）
- G. Tool 执行入口 = agno agent 调用我们注册的 `weknora_search` async 函数；H. 工具结果由 agno 加回 messages（下一轮 _format_all_messages 可见）
- 结论：**子类化 OpenAIChat 是最小可靠方案**（不改 site-packages），配合 Langfuse 官方 OpenAI drop-in（`langfuse/openai.py`，SDK 自带）自动记录每次真实 completions.create 为独立 Generation

## Langfuse 埋点现状（基线实测 trace 888de611）
- observations: `chat(SPAN) → agno-agent(GENERATION, 包裹整个 Run) → weknora_search(TOOL)`
- **缺口确认：Q02 实际 2 次模型调用，Langfuse 仅 1 个 Generation**（agno-agent 混为一个）
- weknora_search TOOL 只记录数量摘要（query→hits 数）
- TraceView.jsx 存在 600 字符截断；studio traces API deep=true 输出 JSON.stringify 截断 600（trace-io）；observations 脱敏保留 input/output 原样
- 顶层 input/output/metadata 均未脱敏（当前环境模拟数据，低风险，但 V2.1 需补递归脱敏）

## 前端 Trace 入口盘点（重复项）
1. MessageItem 内联 trace-inline-wrap（V2 加）→ 本次删除
2. ContextPanel 执行过程 Tab（run snapshot 摘要）
3. TracesPage + TraceView（调试中心）→ 本次移出一级菜单
4. Chat 消息 trace_url 原生跳转链接 → 本次删除

## 基线运行记录
Q02：Run 完成，TTFT≈检索+首模型调用（约 8s），总 12.9s；当前前端节点数=3（span+generation+tool），实际模型调用=2 → 差异根因=整 Run 单 Generation 埋点。
