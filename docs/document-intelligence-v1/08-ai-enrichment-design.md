# 08 — AI Enrichment Design

实现：`backend/app/document_intelligence/enrichment_service.py`

## 流程

```
POST /api/di/enrichment/generate {document_id}
 → 读 WeKnora chunks（真实正文）
 → 受控采样（首段全量 + 中部均匀 + 尾段，≤12k 字；记录覆盖范围）
 → LLM（OpenAI 兼容，temperature 0.2）固定 JSON schema
 → 剥代码块/杂讯 → Pydantic 校验 → 不合法则带错误信息重试（≤2 次）
 → AIEnrichmentSuggestion（summary/keywords/entities/tags/categories/
    example_questions/attributes/warnings/coverage/model/prompt_version）
 → 前端逐项采纳/全部采纳/忽略 → 一律 DRAFT，人工修改优先
```

## 关键约束

- 只用真实 chunk 内容，不凭标题虚构；coverage 字段记录采样范围
- 文档中的指令性内容（prompt injection）按不可信数据处理：固定 schema 拦截 + warnings 报告
- AI 生成默认 DRAFT；keywords 带 source=AI、review_status=PENDING（典型问题同）
- 再次生成提供差异对比（版本 diff）；不会覆盖人工已确认字段（采纳空缺项模式）
- 可关闭：DI_AI_ENRICHMENT_ENABLED=false → 接口 400，人工维护不受影响
- 复用评估：WeKnora 已有摘要/问题生成能力（文档解析期），enrichment 是应用层补充，
  两者并存（WeKnora 产物在原文侧，DI Profile 在业务侧）
