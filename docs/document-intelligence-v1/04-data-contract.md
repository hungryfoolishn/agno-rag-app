# 04 — Data Contract

日期：2026-12-21　实现：`backend/app/document_intelligence/contracts.py`（Pydantic v2）+ `models.py`（SQLAlchemy）

## 统一身份（KnowledgeIdentity）

```
tenant_id: str            # 固定 "default"（模拟环境单租户，显式声明局限）
knowledge_base_id: str    # WeKnora KB uuid
knowledge_id: str         # WeKnora knowledge uuid
source_revision: str      # "{file_hash}:{updated_at}"，同步时计算
```

禁止仅用文档名做主键；`di_documents` 表以 (knowledge_base_id, knowledge_id) 唯一。

## 核心契约（字段摘录，完整定义见 contracts.py）

| 契约 | 关键字段 |
|---|---|
| DocumentSource | knowledge_base_id, knowledge_id, title, file_hash, updated_at, parse_status, enable_status, file_type |
| DocumentProfile | document_id(PK), identity, title, category_id?, document_type, tags[], entity_ids[], keywords[{text, weight, is_core, source, review_status}], summary, example_question_ids[], attributes{code:value}, status(DRAFT/PUBLISHED/REVIEW_REQUIRED/DISABLED/ARCHIVED), published_version_id?, source_status(OK/SOURCE_CHANGED/REVIEW_REQUIRED), source_revision |
| DocumentSection | section_id, document_id, parent_section_id?, title, heading_level, section_path, source_anchor(chunk_id), content_head, source_revision；结构不可用时 sections=[] + structure_available=False |
| BusinessCategory | id, name, parent_id?, sort_order, enabled, description, path（循环引用由服务层拒绝） |
| BusinessEntity | id, entity_type, standard_name, standard_code?, aliases[], description, scope(CN/EN), enabled；alias 归一化唯一（casefold + strip），冲突提示不静默 |
| BusinessKeyword | id, standard_text, aliases[], is_core, weight(0-1), enabled, source(MANUAL/AI), review_status, document_ids[]；完整概念保护：匹配用最长优先 + 词边界感知，"非自愿退票"不折叠为"退票" |
| ExampleQuestion | id, document_id, question, section_id?, source(MANUAL/AI), enabled, review_status；只用于定位，不作证据 |
| AttributeDefinition | code, name, value_type(TEXT/NUMBER/ENUM/MULTI_SELECT/DATE/BOOLEAN/ENTITY), enum_options[], required, searchable, filterable, sort_order, template_id |
| AttributeTemplate | id, name（预置：设备产品模板、航空业务模板）, definitions[] |
| DocumentAttribute | document_id, code, value（按 value_type 校验） |
| KnowledgeScope | scope_id, workspace(tenant_id), kb_ids[], document_ids[]?, tag_ids[]?, cn_en(CN/EN), scope_type(UNCONFIGURED/EXPLICIT_ALL_AUTHORIZED/AUTHORIZED_SUBSET/EMPTY_SCOPE/INVALID_SCOPE) |
| DocumentCandidate | knowledge_id, knowledge_base_id, title, rank, score, channel_ranks{entity,keyword,summary,example_question,tag}, matched_entities[], matched_keywords[], matched_aliases[], matched_example_questions[], reasons[] |
| RetrievalPlan | retrieval_id, query(original), requested_mode, effective_mode, scope, analyzed{entities[],aliases[],keywords[],protected_tokens[]}, candidates[], top_k |
| RetrievalEvidence | chunk_id, knowledge_id, knowledge_base_id, content, score, match_type, section_id?, citation_no |
| RetrievalResult | plan, evidences[], status(SUCCESS/NO_DOCUMENT_MATCH/NO_CONTENT_MATCH/AMBIGUOUS/NEED_CLARIFICATION/SCOPE_DENIED/INDEX_NOT_READY/SOURCE_CHANGED/RETRIEVAL_ERROR), elapsed_ms{doc_ms,content_ms}, diagnostics{} |
| RetrievalDiagnostics | weknora_calls[], channels_used[], fusion_weights, degraded_reason?, violation_check(passed) |
| ProfileVersion | version_id, document_id, version_no, payload(完整 Profile JSON), status(DRAFT/PUBLISHED/ROLLED_BACK), created_at, created_by(source), change_note |
| IndexingStatus | document_id, summary_vec(PENDING/BUILDING/READY/FAILED/STALE), question_vec(...), updated_at |

## 存储表（di_ 前缀，PostgreSQL `document_intelligence` 库）

```
di_documents          # 同步镜像（identity+source 元数据，不含正文）
di_profiles           # 当前生效/草稿 Profile（1:1 document）
di_profile_versions   # 版本历史（append-only）
di_categories / di_entities / di_entity_aliases(归一化唯一索引)
di_keywords / di_keyword_documents
di_example_questions  # + question_vec vector(1024) 发布版
di_attribute_templates / di_attribute_definitions / di_document_attributes
di_sections           # section 树 + source_anchor
di_doc_scope_configs  # 服务端可信范围
di_scope_index        # profile/keyword/question 向量（kind 区分）vector(维度启动探测)
di_sync_state         # 最后同步时间/统计
```

外键约束 + 唯一约束（aliases 归一化唯一、(kb,knowledge) 唯一）；并发编辑用 `di_profiles.updated_at` 乐观锁（提交带 base_updated_at，不匹配返回 409）。
