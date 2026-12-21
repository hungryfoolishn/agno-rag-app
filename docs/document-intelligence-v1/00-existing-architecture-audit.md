# 00 — Existing Architecture Audit

日期：2026-12-21　审计人：主 Agent（Phase 0）

## 1. Git 与项目目录

| 项 | 值 | 验证方式 |
|---|---|---|
| 项目目录 | `/data/python/agno-rag-app` | VERIFIED_BY_RUNTIME |
| 分支 | 实施分支 `codex/document-intelligence-v1`（自 main 创建） | VERIFIED_BY_RUNTIME |
| 审计时 HEAD | `8460afe`（main 与远端一致，工作区干净，无 stash） | VERIFIED_BY_RUNTIME |
| 任务书历史基线 | `b111887`（仅为参考，实际 HEAD 领先 2 个提交：v1.0.0 tag + 方案文档） | VERIFIED_BY_RUNTIME |
| remote | `git@github.com:hungryfoolishn/agno-rag-app.git` | VERIFIED_BY_RUNTIME |
| 工作区用户未提交修改 | 无（无需 worktree 隔离） | VERIFIED_BY_RUNTIME |

`.gitignore` 已排除：`.env`、`.venv/`、`node_modules/`、`dist/`、`weknora/`（vendored clone 不入库）。

## 2. Docker 运行环境（全部 VERIFIED_BY_RUNTIME）

| 容器 | 镜像 | 状态 | 端口 |
|---|---|---|---|
| agno-frontend | agno-rag-app-frontend（本地构建） | Up 3 days | 8060→80 |
| agno-backend | agno-rag-app-backend（本地构建） | Up 3 days | 8061→8080 |
| WeKnora-langfuse-web | langfuse/langfuse:3 | Up 3 days | 8062→3000 |
| WeKnora-frontend | wechatopenai/weknora-ui:latest | Up 3 days | 8063→80 |
| WeKnora-app | wechatopenai/weknora-app:latest | Up 2 days (healthy) | 8064→8080 |
| WeKnora-postgres | paradedb/paradedb:v0.25.11-pg17 | healthy | 内部 5432 |
| WeKnora-redis | redis:7.0-alpine | Up | 内部 6379 |
| WeKnora-docreader | wechatopenai/weknora-docreader:latest | healthy | 内部 50051 |
| WeKnora-langfuse-worker | langfuse/langfuse-worker:3 | Up | 内部 3030 |
| WeKnora-langfuse-clickhouse | clickhouse/clickhouse-server:24.8 | healthy | 内部 |
| WeKnora-langfuse-minio | pgsty/minio:RELEASE.2026-08-04T00-00-00Z | healthy | 9100/9101 |
| ollama | ollama（本机 11434） | Up 10 days | — |

- 网络：`weknora_WeKnora-network`（外部网络，agno-backend 加入）；compose 文件 `weknora/docker-compose.yml`（--profile langfuse）与根 `docker-compose.yml`（backend+frontend）。
- 数据库：WeKnora 用 **PostgreSQL/ParadeDB pg17**（含 pgvector、BM25 `|||` 操作符）；Langfuse 独立 clickhouse+postgres+minio；应用侧会话为 SQLite。
- 资源：磁盘 2.9T 可用，内存 81G 可用。持久卷：`weknora_postgres-data`、`agno-rag-app_backend-data` 等（清单见 compose）。
- 敏感变量未在本文记录（符合审计要求）。

## 3. 现有应用代码结构（VERIFIED_BY_BOTH）

- `backend/app/`：main.py（FastAPI + SSE `/api/chat/stream`）、agent.py（agno 3.3，weknora_search 工具）、weknora_client.py（knowledge-search 客户端）、sessions.py（SQLite 会话/消息）、tracing.py（Langfuse 5.x OTel 插桩）、config.py。
- `frontend/src/`：App.jsx（单页：会话列表 + 流式对话 + 引用卡片 + trace 链接 + RAG 开关）、api.js。
- 鉴权：WeKnora 租户 API key（X-API-Key，full_access），配置于 `.env`。
- 现有 chat 模式：Agent 挂 weknora_search 工具做全库检索；Langfuse trace URL 返回前端。

## 4. 已有知识增强能力（WeKnora 原生，均 VERIFIED_BY_RUNTIME）

| 能力 | 状态 | 说明 |
|---|---|---|
| 自动文档摘要 | ✅ | `summary_status`/`description`（LLM 产物，已验证 10/10 生成） |
| Profile 结构化描述 | ✅ | `profile`: gist/topics/doc_type/typical_question（已验证） |
| 自动标签关联 | ✅ | `auto_tag_config`（从已有标签池选择，`knowledge_tag_relations`） |
| 标签管理 API | ✅ | `GET/POST /knowledge-bases/{id}/tags` |
| 问题生成 | ✅ | `question_generation_config`，chunk metadata `generated_questions`（每 chunk 3 条） |
| FAQ 管理 | ✅ | `/knowledge-bases/{id}/faq/*` |
| 文档自定义元数据 | ✅ | `custom_metadata`、`metadata` 字段 |
| 文档级检索 | ✅ | **hybrid-search + knowledge_ids 服务端强制**（本次新核实，见 01/02 文档） |
| 章节结构 | ✅ | chunks 有 parent/child（parent_chunk_id）+ Markdown 标题 |
| 动态业务属性 | ⚠️ 部分 | 仅 `custom_metadata` JSON，无字段定义/校验体系 → 需自建 |
| 业务关键词概念体系 | ❌ 无 | 分词 Token ≠ 业务概念；需自建 |
| 实体/别名管理 | ❌ 无 | 需自建 |
| 草稿/发布/版本 | ❌ 无 | 需自建 |

**结论**：检索底座复用 WeKnora；知识治理层（Profile 维护、实体/别名/关键词、发布版本、验证工作台）为本项目自建，符合任务书"优先复用、不重复建设"。

## 5. 风险与注意事项

1. 发布版 weknora-docreader 镜像缺 `init_token.py`，已 overlay 补丁（重拉镜像会回退，见系统记忆）。
2. `knowledge-search` 的 `knowledge_ids` 参数在无 mentioned_items 时**被忽略**——不得用它做文档限定（用 hybrid-search）。
3. 文档停用（enable_status=disabled）**不影响检索召回**（chunks 表 is_enabled 是 chunk 级）——应用层必须按 enable_status 过滤候选。
4. `/auth/login` 有公共限流，脚本鉴权一律走 X-API-Key。
