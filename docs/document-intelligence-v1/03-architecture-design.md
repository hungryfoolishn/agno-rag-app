# 03 — Architecture Design

日期：2026-12-21　状态：Phase 1

## 1. 总体架构（模块化单体，不新增微服务）

```
React Frontend (8060, 现有 nginx)
    ├── 智能问答（现有 Chat，不动）
    └── 知识管理 SPA 路由（新增）
        ↓ /api/*
FastAPI backend (8061, 现有容器)
    ├── 现有层：agno chat / SSE / sessions(SQLite) / langfuse tracing
    └── document_intelligence/（新增模块）
        ├── Knowledge Sync          ← WeKnora 文档目录同步
        ├── Profile Management      ← 文档知识描述 CRUD
        ├── Category/Entity/Keyword/Question/Attribute Services
        ├── AI Enrichment           ← LLM 草稿生成
        ├── Version & Publishing    ← 草稿/发布/版本/回滚/增量索引
        ├── Document Retrieval      ← 两级检索编排
        └── Retrieval Validation    ← 对照实验
            ↓ WeKnora Adapter（weknora_client.py 扩展）
        WeKnora API (8064)
            ↓
        PostgreSQL storage (8062 之外的 WeKnora-postgres 容器)
```

## 2. 核心技术决策

| 决策 | 选择 | 理由 |
|---|---|---|
| 应用框架 | 现有 FastAPI 追加路由前缀 `/api/di/*` | 单体、共享鉴权与 Langfuse |
| 业务库 | **WeKnora 同一 postgres 容器内独立数据库 `document_intelligence`** | 逻辑隔离（任务书允许独立数据库）；不写 WeKnora 核心表；复用 ParadeDB 自带 pgvector |
| ORM/迁移 | SQLAlchemy 2.0 + Alembic | 成熟、可重复迁移 |
| 校验 | Pydantic v2 | FastAPI 原生 |
| 语义索引（摘要/典型问题） | **pgvector**（paradedb 镜像自带），应用层精确余弦 + ivfflat 可选 | 小规模（千级文档），不引入独立向量库 |
| Embedding | 复用 ollama bge-m3（`/api/embeddings`），维度**启动时探测**，不写死 | 任务书要求 |
| LLM | 现有 OpenAI 兼容配置（ark glm-5-3-flash） | AI Enrichment 复用 |
| 前端 | 现有 React+Vite 加路由（react-router-dom） | 无需新框架 |
| 鉴权 | 模拟环境：服务端范围配置 + API token 头（`X-DI-Token`，可配置）保护管理接口；Chat 保持原样 | 无企业认证体系，明确局限 |

## 3. 与 WeKnora 的边界

- 只通过 WeKnora HTTP API 交互（文档列表、chunks、hybrid-search、knowledge-search、tags）
- 业务库表全部 `di_` 前缀，禁止写 WeKnora 核心表（knowledges/chunks/knowledge_tags...）
- 原始文档正文一律从 WeKnora 读，不在业务库存正文（只存派生描述）
- source_revision 取 WeKnora `updated_at + file_hash`，用于变更检测

## 4. 代码组织

```
backend/app/document_intelligence/
    __init__.py          # 模块装配 + FastAPI router 注册
    config.py            # DI_* 环境配置
    contracts.py         # 全部 Pydantic 契约（04 文档）
    models.py            # SQLAlchemy 表模型（di_*）
    database.py          # engine/session/migration helper
    repository.py        # 通用持久化
    sync_service.py      # WeKnora 同步（幂等/分页/变更检测）
    profile_service.py   # Profile CRUD + 校验
    category_service.py
    entity_service.py
    keyword_service.py
    question_service.py
    attribute_service.py
    section_parser.py    # 章节树（Markdown 标题 + chunks）
    enrichment_service.py# AI 草稿
    publishing_service.py# 发布/版本/回滚/冲突检测
    indexing_service.py  # 增量语义索引（pgvector）
    retrieval/
        scope.py         # 范围解析（06 文档）
        analyzer.py      # 查询理解（实体/别名/关键词匹配）
        channels.py      # A/B/C/D 四通道
        fusion.py        # 加权 RRF + 命中原因
        orchestrator.py  # 模式编排（native/tag_scoped/profile_scoped/profile_augmented）
        evidence.py      # 证据校验与引用编号
    api/
        documents.py categories.py entities.py keywords.py
        attributes.py enrichment.py publishing.py retrieval.py
```

简单模块允许合并为单文件多类，不建空文件。

## 5. 部署变化

- 现有 backend 容器追加环境变量（`.env.example` 提供）与 `document_intelligence` 数据库连接
- 数据库初始化：`python -m app.document_intelligence.database init`（幂等建库+建表+迁移），容器启动 entrypoint 执行
- 不新增容器、不动 WeKnora/Langfuse
