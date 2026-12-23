# 01 — Existing UX Audit（改造前）

截图：screenshots/before/（11 张，Playwright 实拍，来源 DI v1 验收）。

## 体验问题清单（改造目标）

| # | 问题 | 位置 | V2 对策 |
|---|---|---|---|
| U1 | Chat 与知识工作台双壳割裂，无统一导航 | App.jsx vs Layout.jsx | 统一 AppShell 四工作区 |
| U2 | Emoji 当图标、无统一设计语言 | 全站 | Lucide SVG + Antd Token |
| U3 | 回答的引用与检索候选无区分；引用卡片无章节/版本信息 | Chat | ContextPanel Tab A（知识依据） |
| U4 | 刷新后丢失当次执行信息（模式/候选/耗时），只有 trace_url 文本 | Chat | Run Snapshot + Tab B/C |
| U5 | 从回答无法直达"用原问题做检索验证"——需要手动复制问题 | Chat | 检索验证按钮自动带入 |
| U6 | 从回答无法创建 Bad Case | 无此功能 | 反馈 Tab D + 问题中心 |
| U7 | 文档编辑器无原文对照（只有章节头内容 200 字） | DocumentEditor | 双栏编辑器：原文（Markdown 预览+章节树）｜知识维护 |
| U8 | 模板硬编码「设备产品模板」 | DocumentEditor TabBasic | 动态模板选择 |
| U9 | Langfuse/WeKnora 入口跳原生站，无站内 Trace 视图 | 全站 | Developer Workspace Trace 列表+详情 |
| U10 | 检索 Lab 无业务/技术双模式，无草稿 vs 发布对比 | RetrievalLab | 重构 Lab + 三种对比 |
| U11 | 无 Bad Case 管理 | 无 | 问题中心 + 状态机 + 验证记录 |
| U12 | 会话不能重命名、不能搜索、不能停止生成 | Chat | Chat Workspace 重构 |
| U13 | 服务器 IP 硬编码在前端 config | api.js | BFF 统一下发 |
| U14 | 状态管理分散，无请求缓存/防抖/取消 | 各页 | TanStack Query |

## 保留优势（不推翻）

- SSE 流式与引用编号方案已稳定；DI 治理功能完备（29 API）；检索编排已达标（96.4% Hit@3）
- 旧 /di/* 路由保留重定向兼容
