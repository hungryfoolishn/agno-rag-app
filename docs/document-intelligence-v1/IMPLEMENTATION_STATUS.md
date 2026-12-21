# IMPLEMENTATION STATUS — Document Intelligence V1.0

最后更新：2026-12-21（全部 Phase 完成，最终报告见 FINAL_REPORT.md）

## 阶段进度

| Phase | 状态 | 说明 |
|---|---|---|
| 0 Audit | ✅ | 1d0517d |
| 1 Architecture & Contract | ✅ | 065d45d |
| 2 Data Foundation | ✅ | 6e0cf68 |
| 3 Studio 前端 | ✅ | 42144f2 |
| 4 AI Enrichment | ✅ | 42144f2（10/10 文档已富化发布） |
| 5 Document-Level Retrieval | ✅ | 42144f2（4 模式全部 SUCCESS） |
| 6 Retrieval Validation Lab | ✅ | 11 张截图 0 控制台错误 |
| 7 Evaluation | ✅ | 60 case 数据集，E01-E07 五轮真实实验，维护实验 8 项 |
| 8 Deployment & Final Review | ⬜ | 部署已实现在容器中，最终报告待写 |

## 已确认事实（新增）

8. pgvector 列必须用 mapped_column(Vector()) 声明；裸类型实例不生成列（踩坑已修）
9. pgvector 读取值用 _as_list() 适配（to_list/list/字符串解析）
10. analyzer 实体匹配：保护 token → token 切分 → N-gram 三级；型号串（SL-GW4000）走 token 级
11. publish 会刷新 draft_updated_at → 客户端保存-发布链路要带最新 base（乐观锁）
12. 容器内启动 lifespan 的 init_schema 需 30s+ 才监听端口（脚本要等 health）
13. AI 生成的实体名带噪声（昆仑（KunlunDB））→ seed_standard_entities 预置标准实体修正

## 检索质量现状（profile_scoped, top5）

- 实体+关键词查询：目标文档 3 通道命中 0.014 vs 噪声 0.003（4.7x 分离）
- 别名（昆仑DB）/型号（SL-GW4000）：正确命中
- 概念不存在：仅 summary 弱候选（0.003 单通道）

## 下一步

Phase 7：构建 60 条 golden dataset（开发/维护/保留三分）→ 跑 E01-E07 → 计算指标 →
业务自维护实验一~八 → Phase 8 最终报告。

## 技术阻断

无。
