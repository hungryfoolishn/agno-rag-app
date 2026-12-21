# E01–E07 对照实验结果（真实 API）

样本: 60 条（split=all）· embedding bge-m3 · LLM 不参与检索

| 实验 | Hit@1 | Hit@3 | Hit@5 | MRR | Action准确率 | 越权 | P50 | P95 |
|---|---|---|---|---|---|---|---|---|
| E01 Native WeKnora Retrieval | 95% | 98% | 100% | 0.969 | 91% | 2 | 594.0ms | 1069.0ms |
| E02 Tag Scoped Retrieval | 95% | 98% | 100% | 0.969 | 91% | 2 | 599.0ms | 963.0ms |
| E03 Document Business Keyword Retrieval | 34% | 34% | 34% | 1.0 | 30% | 2 | 3665.0ms | 7502.0ms |
| E04 Entity + Alias Retrieval | 50% | 50% | 50% | 1.0 | 50% | 0 | 2333.0ms | 7467.0ms |
| E05 Example Question Retrieval | 18% | 18% | 18% | 1.0 | 11% | 2 | 7374.0ms | 7702.0ms |
| E06 Complete Document Profile Retrieval | 71% | 96% | 96% | 0.867 | 86% | 4 | 7367.0ms | 7717.0ms |
| E07 Document Profile Augmented Retrieval | 71% | 96% | 96% | 0.867 | 86% | 4 | 7769.0ms | 8155.0ms |