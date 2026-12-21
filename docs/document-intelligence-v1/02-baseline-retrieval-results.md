# 02 — Baseline Retrieval Results（Phase 0 T01–T10）

日期：2026-12-21　全部为真实 WeKnora API 调用（脚本 `evaluation/experiments/phase0_retrieval_tests.py`，原始数据 `evaluation/reports/phase0_retrieval_results.json`）。

测试环境：测试知识库2（10 份模拟文档：昆仑数据库/星链网关/朱雀防火墙/麒麟充电桩/白泽AI/玄武门禁/青鸾客服/腾蛇大屏/烛龙日志/极光平台），共享术语如"最大吞吐量/默认超时/慢查询阈值"。

## 结果汇总

| 用例 | 请求 | 结果 | 结论 |
|---|---|---|---|
| T01 全库检索 | knowledge-search, 5 | 5 条跨 6+ 文档混排 | ✅ 基线正常 |
| T02 指定单文档 | knowledge-search + knowledge_ids=[昆仑] | ❌ **返回其他 5 个文档（参数被忽略）** | knowledge-search 单独传 knowledge_ids 无效 |
| T03 指定多文档 | knowledge-search + [昆仑,星链] | ❌ 越界 | 同上 |
| T04 范围逃逸 | knowledge-search 限定2文档问麒麟内容 | ❌ 麒麟排 Top1 | 同上 |
| T05 无效ID | knowledge-search + 假ID | ❌ 等同全库 | 同上（不校验） |
| T06 空候选 | knowledge_ids=[] | 5 条全库 | 空=不限定 |
| T07 跨库隔离 | 未绑定embedding的KB | count=0，**未自动回退其他KB** | ✅ 库间隔离 |
| T08 标签+文档 | knowledge-search + tag[数据库] + ids[昆仑,麒麟] | count=1 仅昆仑 | ✅ mentioned_items 路径下 ids 交集生效 |
| T08b 仅标签 | mentioned_items tag[数据库] | count=1 昆仑 | ✅ 标签范围生效 |
| T09 停用文档 | 专用测试文档 PUT disabled | **停用后全库检索仍命中（hit=True）** | ⚠️ 停用不影响召回，应用层必须过滤 |
| T10 ID 稳定性 | 同查询×2 | chunk_ids 完全一致；响应含 knowledge_id/chunk_id/knowledge_base_id | ✅ 可追溯 |

## 决定性补充实验（hybrid-search 文档限定）

| 用例 | 请求 | 结果 |
|---|---|---|
| H1 不限定 | hybrid-search | 5 条混排 |
| H2 ids=[昆仑] | 严格 2 条，全部昆仑（1.00/0.99） | ✅ |
| H3 ids=[麒麟]（问数据库参数） | 严格 2 条全部麒麟（内容无关也只出麒麟） | ✅ 真实范围召回 |
| H4 无效ID | count=0 | ✅ 不自动扩大 |
| H5 空列表 | count=5 全库 | 空=不限定 |
| H6 两文档+纯关键词 | 4 条严格落在2文档 | ✅ 与模式开关兼容 |
| H7 两文档+纯向量 | 4 条严格落在2文档 | ✅ |
| H8 三文档混合 | 6 条严格落在3文档 | ✅ |
| K1 标签[数据库]∩ids[麒麟]（不相交） | count=0 | ✅ 交集语义，不会偏回全库 |

## 对架构的直接指导

1. **PROFILE_SCOPED 第二阶段 = `POST /knowledge-bases/{kb}/hybrid-search` + `knowledge_ids`**：WeKnora 原生支持真实文档范围召回，无需应用层模拟。
2. **NATIVE 基线 = `POST /knowledge-search`**（现有 weknora_client 行为）。
3. **TAG_SCOPED = knowledge-search + mentioned_items**（文档级解析 + 放宽阈值；此路径下 knowledge_ids 交集生效，可组合）。
4. **应用层必须过滤 enable_status=disabled 的候选**（T09），并校验返回结果的 kb_id/knowledge_id 是否在请求范围内（防御性，双保险）。
5. hybrid-search 必传字段名是 `query_text`；`rerank` 是对象不是布尔（布尔→400）。
