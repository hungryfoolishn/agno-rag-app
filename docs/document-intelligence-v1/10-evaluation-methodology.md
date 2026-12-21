# 10 — Evaluation Methodology

实现：`evaluation/run_evaluation.py`、`evaluation/datasets/golden_v1.json`

## 数据集

60 条用例、9 类：产品名 10 / 别名 8 / 专业术语 8 / 长自然语言 8 / 相似文档干扰 8 /
典型问题改写 6（3 组同源） / 多实体 4 / 需澄清 4 / 无答案 4。

**三分原则**：dev（开发调参）/ maint（维护实验用）/ held（保留评测）。
同源改写打 group 标（G1-G3），改写对分属 maint，确保评测问题与典型问题库非同一句。
无答案样本单列（不计入 Hit/MRR），避免指标混用。

## 实验

E01 native / E02 tag_scoped / E03 keyword 单通道 / E04 entity 单通道 /
E05 example_question 单通道 / E06 profile_scoped 全通道 / E07 profile_augmented。

统一预算：top_k=5、同一 KB、同一 embedding（bge-m3）、无 rerank、LLM 不参与检索。

## 指标

- 文档级：Hit@1 / Hit@3 / Hit@5 / MRR（仅对 relevant 非空样本）
- 行为正确率：ANSWER（命中且不触 forbidden）/ ANSWER_MULTI（≥2 个 relevant 命中）/
  NO_ANSWER（无强候选且不触 forbidden）/ NEED_CLARIFICATION
- 越权：forbidden 文档进入候选 = violation（计数）
- 工程：P50/P95 延迟（客户端侧）、WeKnora 调用次数（diagnostics）
- 有答案/无答案分开计算；无完整相关性标注，不声称全量 Recall（记 NOT_OBSERVABLE 处）

## 业务自维护实验（14.5）

实验一~八见 `evaluation/experiments/maintenance_experiments.py`，全程走 Studio API
（等同 UI 操作），验证草稿隔离、发布生效、增量索引、回滚、原文变更失效、干扰与澄清。
