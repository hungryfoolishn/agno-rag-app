# IMPLEMENTATION STATUS — Document Intelligence V1.0

最后更新：2026-12-21（Phase 0 完成）

## 阶段进度

| Phase | 状态 | Git SHA |
|---|---|---|
| 0 Existing Architecture Audit | ✅ 完成 | （见下方 commit） |
| 1 Architecture & Contract | 🔄 进行中 | — |
| 2 Document Profile Data Foundation | ⬜ | — |
| 3 Knowledge Management Studio | ⬜ | — |
| 4 AI Assisted Enrichment | ⬜ | — |
| 5 Document-Level Retrieval | ⬜ | — |
| 6 Retrieval Validation Lab | ⬜ | — |
| 7 Real Integration & Evaluation | ⬜ | — |
| 8 Docker Deployment & Final Review | ⬜ | — |

## 已确认事实（关键）

1. **hybrid-search + knowledge_ids = 服务端强制文档限定**（T02-T10/H1-H8/K1 全部实测）→ PROFILE_SCOPED 第二阶段用它
2. knowledge-search 的 knowledge_ids 单独传被忽略；仅 mentioned_items 路径交集生效
3. 文档 enable_status=disabled 不影响召回 → 应用层过滤候选
4. hybrid-search 必传 `query_text`；rerank 必须对象格式
5. chunk_id/knowledge_id 跨查询稳定可追溯（T10）
6. WeKnora 原生已有：摘要/profile/标签/生成问题/FAQ/custom_metadata；缺：业务关键词体系、实体别名、草稿发布版本、验证工作台 → 自建
7. 环境：分支 codex/document-intelligence-v1；11 容器健康；ParadeDB pg17；ollama bge-m3 可复用（1024 维，运行时探测不写死）

## 数据库迁移

- 尚未新增（Phase 2 起建立独立 schema：`di_` 前缀，复用 WeKnora postgres 实例的独立数据库 `document_intelligence`，与 WeKnora 核心表隔离）

## 测试结果

- Phase 0 检索实验：T01-T10 全部执行（1 项发现能力缺陷、1 项发现停用缺陷，均已记录并影响架构决策）

## 下一步

Phase 1：03-architecture-design.md / 04-data-contract.md / 05-retrieval-contract.md / 06-scope-and-fallback-policy.md，随后进入 Phase 2 建表。

## 技术阻断

无。
