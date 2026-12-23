# SELF_REVIEW_REPORT.md — UR Intelligence Studio V2.0

**Self Review by Main Agent**（主 Agent 自审，非独立审计）
日期：2026-12-23

## 二十章 18 项检查结论

| # | 检查 | 结果 |
|---|---|---|
| 1 | 只是入口拼接？ | ✅ 无——跨系统对象链（session→message→run→trace→evidence→profile_version→issue）已建且经 Workflow 验证 |
| 2 | 跨系统关联真实存在 | ✅ run snapshot 持久化 + GET /runs/{id}/messages/{id}/context |
| 3 | 仍需复制问题重检索？ | ✅ 否——Chat 检索 Tab"在实验室打开"自动带原问题；Issue 详情一键原问题验证 |
| 4 | 人工找文档 ID？ | ✅ 否——evidence→document_id→编辑器直达 |
| 5 | 历史结果被覆盖？ | ✅ 否——run snapshot 不可变；Lab"C 历史快照 vs 当前"区分展示 |
| 6 | 虚构 Trace/统计？ | ✅ 无——Trace 只渲染 Langfuse 真实节点；Lab 无分项显示 NOT_OBSERVABLE |
| 7 | 文档编辑落库？ | ✅ PUT profile→postgres（截图中 v1-v9 版本链） |
| 8 | 发布=索引可用？ | ✅ 区分：发布 toast 提示"索引更新中"，index_ready 状态展示 |
| 9 | 关闭问题需验证？ | ✅ 服务端强制：无验证记录不能 RESOLVED（update_issue 校验） |
| 10 | 跳转丢上下文？ | ✅ URL 稳定 ID（?q=、?run=、?chunk=）+ 服务端重读 |
| 11 | CORS/凭据/权限 | ✅ 前端零凭据；token 服务端校验；Langfuse secret 在后端 |
| 12 | 新旧页面重复 | ✅ 旧 pages/Chat.jsx/Layout 已删除，/di/* 重定向 |
| 13 | 冗余 API/数据 | ✅ 复用 DI 服务；studio 仅新增快照/问题/观测适配 |
| 14 | 默认检索逻辑变更 | ✅ 未变（DI_RETRIEVAL_MODE=native 保留，实验数据可对照） |
| 15 | 样式问题 | ✅ 20 张截图检查：无重叠/截断/遮挡（1366 下侧栏自动折叠逻辑具备） |
| 16 | 硬编码演示结果 | ✅ 无——演示问题来自真实模拟文档 |
| 17 | 业务自主维护验证 | ✅ Workflow 3/4 API 级 + V1 维护实验 |
| 18 | 仅前端成功后端失败 | ⚠️→✅ 发现并修复 3 例（studio import 缺失/None 字段 NOT NULL/DiDocument 导入），全部以 API 断言复验 |

## 修复清单
- P0：无
- P1：studio.js import 被误删（页面全哑）→ 修复；IssuePages/TracesPage lazy 命名导出崩溃 → 修复；update_issue None 字段 NOT NULL → 修复
- P2：antd v6 装错版本 → 降级 v5；Empty 常量名错误；Table rowKey 类型；乐观消息 key 竞态
- P3：citations 字符串未解析；trace 列表混入 cron trace（已过滤 name=chat）

## 遗留（P1/P2）
1. 新前端 JSX（TS 迁移后续做）
2. ContextPanel 数据仅来自 run snapshot，多轮 Tool Call 的中间检索暂合并展示（单请求多次检索在 snapshot 中按次记录，UI 展示为列表）
3. 回归评测集尚未与 evaluation/datasets/golden_v1.json 自动合并（人工确认后手工加入）
