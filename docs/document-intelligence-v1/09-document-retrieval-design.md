# 09 — Document Retrieval Design

实现：`backend/app/document_intelligence/retrieval/`（05 契约的实现细节）

## 两级检索

**第一级（文档定位，4 通道）**

| 通道 | 信号 | 数据源 |
|---|---|---|
| A entity | 标准名/别名/编码（归一化精确匹配，三级候选生成：保护 token → 词 token → N-gram） | di_entities + published payload.entities |
| B keyword | 业务关键词完整概念（最长优先，保护「非自愿退票」vs「退票」） | di_keywords + payload.keywords |
| C summary | query 向量 × 发布摘要向量（pgvector 余弦） | di_scope_index kind=summary |
| D example_question | query 向量 × 典型问题向量 | di_scope_index kind=question |

**融合**：加权 RRF（score=Σ w_c/(k+rank_c)，k=60，仅命中通道求和）；每候选返回
channel_ranks/matched_*/reasons（可解释）。

**歧义**：≥2 个不同实体经 A 通道命中 → ambiguous_entities + NEED_CLARIFICATION
（候选与证据保留供 Lab 查看）。

**第二级（正文检索）**：候选按 KB 分组 → WeKnora `hybrid-search` + `knowledge_ids`
（Phase 0 H2-H8 已验证服务端强制）→ 证据逐条校验（KB∈授权、文档∈选定集合、
enable_status≠disabled、未消失）→ 越界丢弃计数 → chunk 去重 → 引用编号
（单请求全局一致，同文档连续编号）。

## 模式与降级

- native：原始 knowledge-search（基线，行为与 Phase 0 一致）
- tag_scoped：mentioned_items 标签范围（分析出的实体/关键词名映射 WeKnora 标签）
- profile_scoped：两级主链路
- profile_augmented：主链路 + 授权范围内补充召回（knowledge-search）融合，不取消实体强约束

状态机与降级见 06 文档；effective_mode 必返，禁止静默替换。
