# 12 — Deployment Guide

## 拓扑（无新增容器）

```
agno-frontend (8060)  nginx：静态 + /api 反代
agno-backend  (8061)  FastAPI：现有 chat + /api/di/*（Document Intelligence）
WeKnora 全家桶 (8063/8064) + Langfuse (8062)  原有不动
WeKnora-postgres      业务库 document_intelligence（独立 database，di_app 角色）
                      开发用端口 127.0.0.1:15434（仅本机回环）
```

## 首次部署

```bash
# 1. 拉镜像（网络受限服务器必须走代理前缀）
bash pull_images.sh

# 2. 配置 .env（参考 .env.example）：LLM / WeKnora key / Langfuse key / DI_DATABASE_URL / DI_ADMIN_TOKEN

# 3. 启动 WeKnora + Langfuse
cd weknora && docker compose --profile langfuse up -d && cd ..

# 4. 启动应用（首次 --build）
docker compose up -d --build

# 5. 初始化业务库（幂等）：建库建表、预置模板、默认范围配置
curl -X POST http://127.0.0.1:8061/api/di/bootstrap -H "X-DI-Token: $DI_ADMIN_TOKEN"

# 6. 同步文档目录
curl -X POST http://127.0.0.1:8061/api/di/sync -H "X-DI-Token: $DI_ADMIN_TOKEN"
```

数据库/角色创建（di_app、document_intelligence[_test]）见 `weknora` compose 生命周期外的一次性 SQL，
`python -m app.document_intelligence.database init` 会自动补建数据库与扩展（用管理员 URL 时）。

## 配置项（.env）

| 变量 | 默认 | 说明 |
|---|---|---|
| DI_ENABLED | true | 总开关（关闭后 /api/di/* 不注册） |
| DI_DATABASE_URL | — | 业务库连接（容器内用 WeKnora-postgres:5432） |
| DI_ADMIN_TOKEN | — | 写操作管理令牌（X-DI-Token 头） |
| DI_RETRIEVAL_MODE | native | 默认检索模式（native/tag_scoped/profile_scoped/profile_augmented） |
| DOCUMENT_RETRIEVAL_TOP_K | 5 | 文档候选数 |
| DI_AI_ENRICHMENT_ENABLED | true | AI 富化开关（关闭不影响人工维护） |
| DI_EMBEDDING_BASE_URL / DI_EMBEDDING_MODEL | ollama bge-m3 | 语义索引 embedding（维度启动实测） |
| DI_W_ENTITY / DI_W_KEYWORD / DI_W_SUMMARY / DI_W_QUESTION | 0.35/0.30/0.20/0.15 | RRF 通道权重 |

## 升级与回滚

- 升级：`docker compose up -d --build backend frontend`（数据卷不动）
- 回滚应用：`git checkout <旧SHA> && docker compose up -d --build`
- 业务数据回滚：Profile 版本回滚走 UI/API（见 13 手册）；数据库整机回滚用 postgres 卷快照

## 健康检查

- 应用: `GET /api/health`、`GET /api/di/retrieval/config`
- 同步: `GET /api/di/sync/status`
- 索引: `retrieval/config.index_ready`
