# SELF_REVIEW_REPORT.md

**Self Review by Main Agent**（主 Agent 自审，非独立第三方审计）

日期：2026-12-21　对象：codex/document-intelligence-v1 分支全部实现

## 十八项检查结果

| # | 检查项 | 结果 | 说明 |
|---|---|---|---|
| 1 | 只实现前端没有后端 | ✅ 无 | 全部页面有对应 API（29 个 /api/di 路由 + pytest） |
| 2 | UI 显示成功但数据库未更新 | ⚠️→✅ 已修 | 发现 bootstrap seed 不落库问题（ORM 变更检测怪异行为），改为 Raw SQL jsonb 更新并验证 10/10 文档落库 |
| 3 | 发布成功但检索用旧版本 | ✅ 无 | 检索只读 published_payload（测试 test_draft_publish_isolation_and_rollback 覆盖） |
| 4 | 全库搜索后过滤冒充文档限定 | ✅ 无 | 第二阶段用 hybrid-search + knowledge_ids（Phase 0 H2-H8 实测服务端强制）；应用层另有证据校验 |
| 5 | 知识范围扩大 | ✅ 无 | scope 单测覆盖：EMPTY/INVALID/UNCONFIGURED 均零结果；CN/EN 隔离 |
| 6 | 重复文档与重复引用 | ✅ 无 | chunk 去重（orchestrator seen-set）；引用按文档分组连续编号；同步幂等（测试覆盖） |
| 7 | AI 覆盖人工知识 | ✅ 无 | AI 建议一律 DRAFT + 逐项/空缺采纳；测试断言 published_payload 隔离 |
| 8 | 数据库事务不一致 | ✅ 无 | 服务层逐操作 commit；乐观锁 409 冲突路径有测试 |
| 9 | 历史版本无法恢复 | ✅ 无 | 版本表 append-only；回滚生成新版本（实验五 v1-v9 验证） |
| 10 | 默认值/空参数不安全 | ✅ 无 | 空候选=EMPTY_SCOPE 零结果；DI_RETRIEVAL_MODE 默认 native（保守基线） |
| 11 | 分数不可解释 | ✅ 无 | channel_ranks + matched_* + reasons 全量返回；前端标注"相关性≠正确率" |
| 12 | 不必要的模型调用 | ✅ 无 | 查询理解纯规则零 LLM；enrichment 仅按需触发；检索链路无 LLM |
| 13 | 敏感凭据进 Git/日志 | ⚠️→✅ 已修 | 发现 README/脚本硬编码口令泄漏（公开仓库），已移除并**轮换 WeKnora 口令**；.env 不入库；日志无 key（审计过 docker logs 输出点） |
| 14 | 前端交互缺陷 | ⚠️→✅ 已修 | 发现并修复 Table rowKey 字符串崩溃（entities 页白屏）；11 张截图 0 控制台错误 |
| 15 | 测试未覆盖真实执行路径 | ✅ 基本覆盖 | 19 pytest（含 scope/关键词保护/乐观锁/发布隔离/同步幂等/失败不误删）+ 420 次真实检索实验 + 8 项维护实验 |
| 16 | 破坏原有功能 | ✅ 无 | chat/SSE/Langfuse/WeKnora 链路保留；E2E 复测通过（截图 01-chat） |
| 17 | Golden Dataset 硬编码 | ✅ 无 | 检索代码不含产品名；STANDARD_ENTITIES 为模拟数据预置（任务书允许的幂等初始化），golden 判定走 title→id 运行时映射 |
| 18 | 维护依赖开发命令 | ✅ 无 | 实验 8 项全部走 Studio API（等同 UI 操作）验证 |

## 自审中发现并修复的问题清单

1. **凭据泄漏（P0）**：README/phase0 脚本含真实口令 → 已移除 + 轮换
2. **bootstrap seed 不落库（P1）**：ORM JSONB 变更检测在此场景失效 → Raw SQL jsonb
3. **前端 entities 页崩溃（P1）**：Table rowKey 类型处理 → 已修 + 0 控制台错误
4. **profile status 显示错误（P2）**：get_profile 用 payload 旧 status → 以 DB 为准
5. **pgvector 列未创建（P1）**：裸 Vector() 类型不生成列 → mapped_column 修复

## 遗留（未修复，已记录）

- no-answer 强候选误报（4 例）：需按"实体未命中 + 术语未命中"收紧 C/D 通道贡献
- NEED_CLARIFICATION 未覆盖纯术语歧义查询
- profile_scoped P50 7.4s（embedding 单条调用为主）
