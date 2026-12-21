# 06 — Scope & Fallback Policy

日期：2026-12-21　实现：`retrieval/scope.py`

## 范围模型（服务端可信，客户端/LLM 不可扩大）

范围只来自 `di_doc_scope_configs`（服务端配置，管理接口有 token 保护）：

| scope_type | 触发条件 | 行为 |
|---|---|---|
| UNCONFIGURED | 无配置 | 请求返回 SCOPE_DENIED（不默认放开） |
| EXPLICIT_ALL_AUTHORIZED | 显式配置全库（限定 KB 集合） | 全部授权 KB 可检索 |
| AUTHORIZED_SUBSET | 配置了 document_ids/tag_ids 子集 | 仅子集可检索 |
| EMPTY_SCOPE | 显式空集合 | **返回零结果，绝不自动变全库** |
| INVALID_SCOPE | 引用了不存在的 kb/document/tag | 返回 SCOPE_DENIED + 诊断 |

- CN/EN 业务范围隔离：scope.cn_en 字段，检索请求携带 workspace 的 cn_en，跨域配置不合并
- 文档级检索的候选生成也必须在 scope 内（先过滤再检索，不是检索后过滤）
- 第二阶段 hybrid-search 请求范围 ⊆ 授权范围；响应逐条校验归属，越界丢弃 + 记录

## 状态与降级矩阵

| 状况 | 状态码 | 行为 |
|---|---|---|
| 无任何文档命中 | NO_DOCUMENT_MATCH | PROFILE_SCOPED 不降级；AUGMENTED 已有补充通道结果则用 |
| 有文档但无 chunk 命中 | NO_CONTENT_MATCH | 返回候选文档 + 空证据；strict 模式拒答 |
| 语义索引未就绪（C/D 通道） | INDEX_NOT_READY | 降级 A/B 通道（effective_mode 仍标 PROFILE_*，diagnostics 记 channel 跳过） |
| Profile 低置信度 | 正常流程 | 不永久排除文档；仅排序影响；AUGMENTED 补充兜底 |
| WeKnora API 失败 | RETRIEVAL_ERROR | 记诊断；**不得解释为"无知识"**；strict 模式提示稍后重试 |
| 原文档变更（source_revision 不一致） | SOURCE_CHANGED | 该文档描述退出正式检索，需重新审核 |
| 多实体歧义 | AMBIGUOUS / NEED_CLARIFICATION | 返回候选实体列表，不武断作答 |
| 无效/越权范围 | SCOPE_DENIED | 零结果 + 原因 |

## 模拟环境鉴权（明确局限）

- 管理接口（写操作）要求 `X-DI-Token`（配置 `DI_ADMIN_TOKEN`，默认随机生成打印一次）
- 检索接口公开（模拟环境单租户）
- **局限声明**：这是模拟环境的服务端防护，不等同企业多租户安全；未来接 OIDC/JWT 时替换 scope 解析来源即可（接口不变）

## 默认值安全原则

- 空参数/缺配置一律收敛（EMPTY_SCOPE/SCOPE_DENIED），禁止"缺省=全库"
- `DOCUMENT_RETRIEVAL_MODE` 默认 `native`（保留原基线为默认，增强模式显式开启）
