# Agno + Langfuse + WeKnora 一体化 Agent 平台

自建 Agent 对话平台：**agno** 后端（可配置 OpenAI 兼容 LLM）+ **Langfuse** 全链路追踪
+ **WeKnora** RAG 知识库检索 + **React** 流式对话前端（引用溯源 / trace 跳转）。

## 架构

```
前端 React (8060) ──► 后端 FastAPI+agno (8061) ──► LLM（OpenAI 兼容，默认本机 ollama）
                            │  trace ──► Langfuse (8062)
                            │  检索 ──► WeKnora API (8064) / 管理UI (8063)
```

| 服务 | 端口 | 说明 |
|---|---|---|
| 前端 | http://192.168.101.16:8060 | 对话 UI |
| 后端 API | http://192.168.101.16:8061 | FastAPI + agno |
| Langfuse UI | http://192.168.101.16:8062 | 追踪面板（管理员 admin@local.dev / AgnoAdmin#2026）|
| WeKnora UI | http://192.168.101.16:8063 | 知识库管理（登录 agno@local.dev / Agno2026#Key）|
| WeKnora API | http://192.168.101.16:8064 | app 容器 |

当前 LLM：火山方舟 `glm-5-3-flash-260828`（见 `.env`）。

目录：
- `weknora/` — WeKnora 官方仓库（官方 compose，启用 `--profile langfuse`，Langfuse 复用其 postgres/redis）。**不随本仓库分发**，需自行 clone：
  ```bash
  git clone https://github.com/Tencent/WeKnora.git weknora
  ```
- `backend/` — FastAPI + agno（agno 自身 SQLite 存会话记忆 + 自建 sessions 表存消息/引用）
- `frontend/` — React + Vite，nginx 托管并反代 /api
- `docker-compose.yml` — 后端 + 前端（backend 通过外部网络 `weknora_WeKnora-network` 直连 WeKnora/Langfuse）

## 快速开始

```bash
cp .env.example .env   # 填入 LLM / WeKnora / Langfuse 配置
```

## 常用命令

```bash
# 拉镜像（服务器网络受限，必须走 gh-proxy 前缀；见 pull_images.sh）
bash pull_images.sh

# 启动 WeKnora + Langfuse（自动建 Langfuse 组织/项目/API key）
cd weknora && docker compose --profile langfuse up -d

# 启动自建后端 + 前端（首次或代码改动后加 --build）
cd .. && docker compose up -d --build
```

## 更换 LLM

编辑根目录 `.env`（OpenAI 兼容接口均可）：

```
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_API_KEY=sk-xxx
LLM_MODEL=deepseek-chat
```

改完 `docker compose up -d backend` 重启生效。WeKnora 自身的对话模型在其 UI「模型管理」里配置。

## 知识库使用

1. 打开 WeKnora UI (8063) 注册/登录，创建知识库并上传文档
2. 用 WeKnora UI 的「API 密钥」生成一个 key（或由后端 .env 的 `WEKNORA_API_KEY` 指定）
3. 后端 `.env` 填 `WEKNORA_API_KEY`（可留空 `WEKNORA_KB_IDS` 搜索全库），重启 backend
4. 前端打开「知识库检索」开关，回答会带引用来源；每次回答附 Langfuse trace 链接

embedding 已预置本机 ollama `bge-m3:latest`（1024 维），见 `weknora/config/builtin_models.yaml`。

## 测试

```bash
cd backend && .venv/bin/pytest tests/ -q
```
