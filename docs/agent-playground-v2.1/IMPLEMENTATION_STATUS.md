# IMPLEMENTATION STATUS — UR Agent Playground V2.1

最后更新：2026-12-24

| Phase | 状态 | 说明 |
|---|---|---|
| 0 Audit | ✅ | agno 3.3 模型路径 + Langfuse 基线 + 前端 UI 审计 |
| 1 Trace Contract | ✅ | 统一观测契约 + 类型映射 + 去重逻辑 |
| 2 Three-Column Layout | ✅ | 合并侧栏 / 中间问答 / 右侧常驻 Inspector |
| 3 Model Instrumentation | ✅ | Langfuse OpenAI drop-in + Tracker SSE 事件 |
| 4 Tool & Retrieval | ✅ | 五层数据（模型参数→执行参数→请求→响应→返回模型） |
| 5 Execution Inspector | ✅ | Trace 树 + 节点详情 + 搜索 + 展开/收起 |
| 6 Structured Renderer | ✅ | Messages/ToolDefs/Json/Chunk/LongText（无 600 截断） |
| 7 Live + Historical | ✅ | SSE 实时 + Snapshot 自动加载 + Pin/Follow |
| 8 Retrieval/Evidence/Config | ✅ | Inspector 4 Tab（Trace/检索/证据/配置） |
| 9 Browser E2E | ⚠️ 部分 | 核心链路截图完成，会话导航时序问题待修 |
| 10 Docker Deployment | ✅ | 容器重建 + LLM 切换 ark deepseek-v4.1-flash-economy |

## 核心指标
- Langfuse：2 个独立 OpenAI-generation（usage 1011/199 + 250/342）✅
- Run Snapshot：model_call_count=2, tool_call_count=1, 3 observations ✅
- SSE 事件链：run_started → generation_started/completed × 2 → tool_started → retrieval_* → token × N → citations → run_completed ✅

## 已知问题（P1/P2）
1. 会话导航 URL 直达时消息加载有时序竞争（React Query stale-while-revalidate）
2. Tool observation 在 snapshot 中 status 可能为 RUNNING（tool_completed 事件丢失）
3. JSX 未迁移 TS
