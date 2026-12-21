# 15 — Known Limitations

## 已知限制（如实记录）

1. **鉴权为模拟环境级别**：`X-DI-Token` 单令牌 + 服务端范围配置；无企业 SSO/RBAC/审计。
   任务书明确不要求企业级多租户安全。
2. **WeKnora 停用文档仍可被检索召回**（enable_status 不影响 hybrid-search/knowledge-search）
   —— 应用层证据校验会丢弃这些结果（diagnostics.scope_violation_dropped 计数），但
   WeKnora 原生问答（8063 UI）不受此保护。
3. **`knowledge-search` 的 `knowledge_ids` 单独传参无效**（仅 mentioned_items 路径生效）
   —— 文档限定统一走 hybrid-search；此为 WeKnora API 行为，已实测并记录（01 文档）。
4. **WeKnora 内部 BM25/RRF 分项不可观测**：Lab 中显示 NOT_OBSERVABLE，只展示融合后 score。
5. **语义索引为应用层精确余弦**（pgvector 存储，无 ivfflat 索引）：千级文档量级下 P95 可控，
   万级以上需加向量索引。
6. **典型问题/摘要索引仅在发布后更新**：`/index/build` 手动或发布触发；批量发布后需点一次构建。
7. **AI 实体名可能带噪声**（如「昆仑（KunlunDB）」）：已预置标准实体库修正；业务人员可继续在 UI 维护。
8. **自动标签（auto-tag）只从已有标签池选择**，不会新建标签；标签池需人工维护（WeKnora UI）。
9. **section 级检索未实现**（数据模型已保留 section 树与 source_anchor，作为后续扩展）。
10. **实验环境单机**：并发编辑冲突用乐观锁时间戳防护，无实时协同。
11. **浏览器截图验收**：受服务器无图形环境限制，以 API 证据 + 构建产物为替代证据（见 FINAL_REPORT）。
