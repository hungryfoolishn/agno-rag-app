# 00 — Existing System Audit（UR Studio V2 Phase 0）

日期：2026-12-23　审计人：主 Agent

## 1. 基线选择

| 项 | 值 |
|---|---|
| 实施基线分支 | **codex/document-intelligence-v1 @ e96e945**（与远端一致，工作区干净） |
| 选择理由 | 包含 Document Intelligence V1.0 全部实现 + 评测/修复提交；main (8460afe) 无 DI 功能 |
| 新实施分支 | codex/ur-intelligence-studio-v2（已创建） |
| 运行环境 | 11 容器健康（agno×2、WeKnora 全家桶、Langfuse 全家桶、ollama）；端口 8060-8064 |

## 2. 代码审计结论（V1 现状）

**前端**：React 18 + Vite + HashRouter + 自建 CSS（无组件库）。Chat 独立全屏（App.jsx 即 Chat），
知识工作台用独立 Layout —— **双壳割裂**，正是本次要消除的。无统一 Design Token、图标大量使用 Emoji、
无统一缓存层（fetch 分散在各页）、无 Trace/Run 关联 UI。

**后端**：FastAPI 上已有 /api（chat+sessions）与 /api/di/*（29 路由）。缺口：
- 无 Run Snapshot 持久化（消息表只存 citations JSON + trace_url 文本）
- 无 Issues/Bad Case 模块
- 无 Langfuse 查询适配（只有 trace_url 生成）
- 无统一 BFF 上下文端点（/api/workspaces/context 等）
- sessions 无重命名接口

**数据链现状**：message → citations(JSON) → trace_url（弱关联）；run 级信息（模式/候选/耗时）只存在于
当次 SSE 与 Langfuse，刷新后丢失 —— V2 用 Run Snapshot 修复。

## 3. 已知问题复核（V1 SELF_REVIEW 遗留项）

| V1 遗留 | 现状核实 | 分类 |
|---|---|---|
| profile_scoped P50 7.4s | 仍存在（query embedding 单条为主） | 性能 |
| Scope Violation 4 例 | 仍存在（no-answer 强候选阈值 + 术语歧义） | 业务对象误匹配/未澄清，**非权限越权**（证据校验层从未放行越权 KB） |
| 典型问题覆盖不足（E05 18%） | 数据问题：AI 推荐问题未批量确认入库 | 知识覆盖 |
| BM25/RRF 分项不可观测 | 上游限制不变 → Lab 用 NOT_OBSERVABLE 标注 | 不可观测 |
| 硬编码服务器 IP | README/前端 config 接口仍有 192.168.101.16 → 本次改配置化 | 硬编码 |
| DocumentEditor 设备模板硬编码 | `templates.find(t => t.name === '设备产品模板')` 硬编码 → 本次改动态 | 硬编码 |
| AI 实体名噪声 | 标准实体播种已修正；实体通道工作正常（实验七） | 已解决 |

## 4. 可用 API 能力矩阵（02 详细版）

| 能力 | 端点 | 状态 |
|---|---|---|
| 会话/消息 | /api/sessions*, /api/chat/stream(SSE) | ✅ |
| 文档目录/同步 | /api/di/documents, /sync | ✅ |
| Profile CRUD/发布/回滚 | /api/di/profiles* | ✅ |
| 分类/实体/关键词/问题/属性 | /api/di/categories 等 | ✅ |
| 检索（4模式+通道过滤+草稿预览） | /api/di/retrieval/search | ✅ |
| 检索配置 | /api/di/retrieval/config | ✅ |
| AI 富化 | /api/di/enrichment/generate | ✅ |
| 文档原文 | WeKnora GET /chunks/{kid}, /knowledge/{id}/preview | ✅（BFF 待暴露） |
| Langfuse Trace | REST GET /api/public/traces[?id]（basic auth） | ✅（实测列表+详情可用；SDK get_many 观测有超时风险） |
| Run Snapshot / Issues / Context | **无 → 本次新建** | ⬜ |

## 5. V2 改造范围（摘要，详见 03/06 文档）

- 前端：Antd5 + React Query + Zustand 统一壳（AppShell 四工作区），feature 目录重组
- BFF：workspace/runs/issues/observability 模块 + Run Snapshot 表 + Issues 状态机
- SSE：新增 run_started/retrieval_completed 真实事件（来自工具回调，非动画伪造）
- 语言策略：**新模块延续 JSX**（渐进式迁移原则，避免一次性 TS 迁移中断现有功能；记录为有意偏离）
