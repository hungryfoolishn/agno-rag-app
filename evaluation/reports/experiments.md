# E01–E07 对照实验结果（真实 API）

样本: 60 条（split=all）· embedding bge-m3 · LLM 不参与检索

| 实验 | Hit@1 | Hit@3 | Hit@5 | MRR | Action准确率 | 越权 | P50 | P95 |
|---|---|---|---|---|---|---|---|---|
| E01 Native WeKnora Retrieval | 0% | 0% | 0% | 0.0 | 14% | 0 | 617.0ms | 2893.0ms |
| E02 Tag Scoped Retrieval | 0% | 0% | 0% | 0.0 | 14% | 0 | 595.0ms | 965.0ms |
| E03 Document Business Keyword Retrieval | 0% | 0% | 0% | 0.0 | 14% | 0 | 3662.0ms | 7431.0ms |
| E04 Entity + Alias Retrieval | 0% | 0% | 0% | 0.0 | 14% | 0 | 744.0ms | 7267.0ms |
| E05 Example Question Retrieval | 0% | 0% | 0% | 0.0 | 14% | 0 | 453.0ms | 758.0ms |
| E06 Complete Document Profile Retrieval | 0% | 0% | 0% | 0.0 | 16% | 0 | 7353.0ms | 7761.0ms |
| E07 Document Profile Augmented Retrieval | 0% | 0% | 0% | 0.0 | 16% | 0 | 7756.0ms | 8068.0ms |