# 01 — WeKnora Capability Matrix

日期：2026-12-21　来源标注：SRC=VERIFIED_BY_SOURCE（源码）· RT=VERIFIED_BY_RUNTIME（真实请求）· BOTH=VERIFIED_BY_BOTH

WeKnora 部署版本：master clone（2026-12-18，含 v0.9.x 特性），镜像 wechatopenai/weknora-app:latest。
数据库：PostgreSQL/ParadeDB pg17（pgvector + BM25 `|||`）。鉴权：X-API-Key（full_access）。

## A. 知识库

| 能力 | 结论 | 证据 |
|---|---|---|
| List Knowledge Bases | BOTH | `GET /knowledge-bases`（RT 200；SRC router.go） |
| 类型（document/faq） | BOTH | `kb.Type`（SRC types）；实测库为 document 型 |
| 租户范围 | BOTH | API key 绑定 tenant（RT：只能看到本租户 2 个库） |
| 分页 | RT | `page`/`page_size`，列表响应 `data.data` |
| ID | RT | uuid |

## B. 文档

| 能力 | 结论 | 证据 |
|---|---|---|
| List/Get Knowledge | BOTH | `GET /knowledge-bases/{id}/knowledge`、`GET /knowledge/{id}` |
| 原始标题/状态/时间 | RT | `title`/`parse_status`/`enable_status`/`updated_at` |
| Summary | RT | `description` + `profile`（summary_status completed） |
| 原始内容读取 | RT | `GET /knowledge/{id}/preview`、chunks `content` |
| 内容变更检测 | BOTH | `file_hash`/`content_revision`/`updated_at`（SRC types；RT 字段存在） |
| 停用/删除 | RT | `PUT /knowledge/{id}` 可设 enable_status；DELETE 异步任务 |
| ⚠️ 停用后检索 | RT | **enable_status=disabled 不影响召回**（chunks.is_enabled 为 chunk 级）→ 应用层过滤 |

## C. 标签

| 能力 | 结论 | 证据 |
|---|---|---|
| Tag API | BOTH | `GET/POST /knowledge-bases/{id}/tags` |
| Tag-Knowledge 关系 | SRC | `knowledge_tag_relations`（文档级，auto-tag 写入） |
| KB 隔离 | SRC+RT | 标签按 kb 隔离；mentioned_items 需 (tag_id, kb_id) 成对 |
| 文档 vs FAQ | SRC | FAQ 走 chunk 级 tag_id；文档型走 `ListKnowledgeIDsByTagIDs` 文档解析 |

## D. Chunk

| 能力 | 结论 | 证据 |
|---|---|---|
| 按 Knowledge 取 Chunk | BOTH | `GET /chunks/{knowledge_id}`（RT 200，含 metadata.generated_questions） |
| Chunk ID / 父子 | SRC+RT | `parent_chunk_id`、image_ocr/caption 子块（SRC） |
| 标题/章节 | SRC | content 含 Markdown 标题；`source_locators` |
| ⚠️ chunk.tag_id | RT | 文档型 KB 中为空串（标签在文档级 relations） |

## E. 检索（核心）

| 能力 | 结论 | 证据 |
|---|---|---|
| knowledge_base_ids | BOTH | knowledge-search 必传 ≥1 个（RT 400 otherwise） |
| knowledge_ids（knowledge-search） | **RT：仅与 mentioned_items 同用时交集生效；单独传被忽略** | T02/T03/T05 越界；K1 交集语义 |
| knowledge_ids（hybrid-search） | **RT：服务端强制，严格限定** | H2/H3/H6/H7/H8 无越界；H4 无效ID→0；H5 空=全库 |
| mentioned_items（tag scope） | RT | 文档级解析 + DisableRecallThresholds |
| 单/多 Knowledge ID | RT | hybrid-search 均严格生效（≤20，x-agent-maximum） |
| 空文档候选 | RT | `knowledge_ids: []` = 全库（hybrid-search）；**非空集合不会自动扩大**（H4=0） |
| 关键词/向量独立开关 | RT | disable_vector_match / disable_keywords_match 均生效且与文档限定兼容 |
| 服务端重排 | RT | `rerank` 需 RerankOptions 对象（布尔→400）；未配 rerank 模型时默认不 rerank |
| 稳定 ID | RT | T10：chunk_id/knowledge_id/knowledge_base_id 连续两次查询完全一致 |
| match_type | SRC+RT | 0=向量命中，1=关键词命中 |

**核心结论**：第二阶段正文检索使用 `POST /knowledge-bases/{kb_id}/hybrid-search` + `knowledge_ids`（真实文档范围召回，非"全库 TopK 后过滤"）。`knowledge-search` 保留作 NATIVE 基线与标签范围（mentioned_items）检索。

## F. 检索请求字段（hybrid-search，SRC swagger + RT 验证）

- 必传：`query_text`（注意：不是 `query`）、路径 kb_id
- 可选：`match_count`（≤30）、`knowledge_ids`（≤20）、`disable_vector_match`、`disable_keywords_match`、`keyword_threshold`、`rerank`（对象）、`resource_urls`（query 参数：handle/public）
- 响应：`data[]`（含 id/chunk_id、knowledge_id、knowledge_title、content、score、match_type、knowledge_base_id）+ meta

## G. NOT_VERIFIABLE / UNSUPPORTED

- WeKnora 内部 BM25/RRF 原始分项排名：**NOT_OBSERVABLE**（响应只给融合后 score）→ 前端按任务书显示 NOT_OBSERVABLE
- 服务端 rerank 质量（无 rerank 模型配置）：**NOT_VERIFIABLE**（未部署 reranker）
- chunk 级标签写入 API（文档型）：**NOT_VERIFIABLE**（未暴露常规入口）
