# 05 — Retrieval Contract

日期：2026-12-21　实现：`retrieval/orchestrator.py` 等

## 检索模式

```python
class DocumentRetrievalMode(str, Enum):
    NATIVE = "native"                # knowledge-search 全授权范围（现基线）
    TAG_SCOPED = "tag_scoped"        # knowledge-search + mentioned_items(tag)
    PROFILE_SCOPED = "profile_scoped"# 文档定位 → hybrid-search + knowledge_ids
    PROFILE_AUGMENTED = "profile_augmented"  # PROFILE_SCOPED 主通道 + NATIVE 补充通道融合
```

响应必含 `effective_mode`。模式不可用时返回显式状态（INDEX_NOT_READY / SCOPE_DENIED / ...），
**禁止静默替换成 NATIVE 并假装成功**。

## 两级检索流程（PROFILE_SCOPED）

```
query
 → 1. 范围解析 scope（服务端配置，06 文档）
 → 2. 查询理解 analyzer（确定性规则，无 LLM 调用）
      实体标准名/别名（归一化精确匹配）、完整业务关键词（最长优先保护）、
      产品型号/编号、数值/版本/单位保护（不参与分词展开）、保留原始 query
 → 3. 文档级召回四通道（仅 PUBLISHED 描述参与正式检索）
      A Entity：别名/标准名/编码 → di_entities + profile.entity_ids
      B Keyword：业务关键词 + 别名 → di_keywords + profile.keywords（权重加权）
      C Summary：query 向量 × pgvector(di_scope_index kind=summary)
      D Example Question：query 向量 × pgvector(kind=question)
 → 4. 融合 fusion：Weighted RRF（k=60，通道权重可配置，
      默认 entity 0.35 / keyword 0.30 / summary 0.20 / example_question 0.15）
      + 命中原因；无匹配通道不贡献排名
 → 5. 候选选择 top_k（DOCUMENT_RETRIEVAL_TOP_K=5）；
      多候选实体无会话锚定 → AMBIGUOUS/NEED_CLARIFICATION
 → 6. 正文检索：WeKnora hybrid-search + knowledge_ids（真实文档限定，Phase 0 验证）
      逐条校验 kb_id/knowledge_id ∈ 请求集合；越界结果丢弃并记 diagnostics.violation_check
 → 7. 证据 evidence：去重 chunk、引用编号（单请求全局一致），
      保留 kb_id/knowledge_id/chunk_id 供反查
```

PROFILE_AUGMENTED：第 6 步并行跑 NATIVE 补充通道（限授权范围），按 chunk 分数融合去重；
**不取消实体强约束**（实体命中存在时补充通道结果不得引入其他实体文档，除非无可信实体）。

## 融合评分（可解释）

- 每通道内部：实体=精确归一化命中；关键词=最长概念命中×权重；C/D=余弦相似度排名
- RRF 公式：score = Σ w_c / (k + rank_c)，仅对实际命中的通道求和
- 每候选返回 `channel_ranks`、`matched_*`、`reasons[]`（如 "别名命中 KLDB"、"关键词命中 慢查询"）
- 分数仅供参考排序，前端标注"相关性≠业务正确性"

## 证据约束

- 摘要/关键词/典型问题/标签只用于**定位**，最终答案证据 = 原始 chunk
- 严格知识库模式（strict_kb_qa=true）下证据不足 → 不依赖模型自身知识编造
- 通用聊天模式保留（现有行为不变）

## Agno 工具集成

保留 `weknora_search(query, match_count)` 简单签名；内部走 Retrieval Orchestrator
（模式由服务端配置 `DOCUMENT_RETRIEVAL_MODE` 决定）；修复引用编号全局一致性
（多轮工具调用共享编号表、重复 chunk 去重）。
