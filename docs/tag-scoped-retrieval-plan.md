# 方案：weknora_search 工具支持标签限定检索

日期：2026-12-19　状态：待评审

## 1. 背景与目标

WeKnora 的检索支持用标签（tags）**圈定检索范围**：把标签解析成文档集合后，
向量+关键词检索只在这些文档内进行，并放宽召回阈值。实测（2026-12-19）：

```
"设备的最大吞吐量是多少"
├─ 全库检索：zhuque-firewall / starlink-gateway / qilin-charger 混排
├─ 限定【网络设备】：starlink-gateway(0.995) / zhuque-firewall(0.989)
└─ 限定【数据库】  ：kunlun-db(0.9999)
```

目前自建后端的 `weknora_search` 工具是全库检索，标签没有参与。

**目标**：让 agno Agent 在对话时能利用标签缩小检索范围——由 Agent 根据
问题领域自己决定是否传标签、传哪些标签。

## 2. 接口机制（已核实 WeKnora 源码与 swagger）

- 检索入口 `POST /api/v1/knowledge-search`，请求体支持 `mentioned_items`：
  ```json
  {"query": "...", "knowledge_base_ids": ["..."], "match_count": 3,
   "mentioned_items": [{"type": "tag", "id": "<tag_id>", "kb_id": "<kb_id>", "name": "数据库"}]}
  ```
- 标签是**知识库级别**的（`knowledge_tags` 表按 KB 隔离），同名标签可能存在于
  多个 KB。服务端走 `ListKnowledgeIDsByTagIDs` 做「文档级标签解析」（FAQ 型
  KB 除外，走 chunk 级过滤）。
- 标签清单：`GET /api/v1/knowledge-bases/{kb_id}/tags`（分页，`data.data`）。

## 3. 设计

### 3.1 数据流

```
用户提问
  → build_agent（每次请求都会执行）
      → TagCache.get()            ← 新增：全量标签缓存 {name: [(tag_id, kb_id), ...]}
      → 把标签名注入 weknora_search 的工具描述（Agent 可见）
  → Agent 推理，调用 weknora_search(query=..., tags=["数据库"])
      → WeKnoraClient.search(query, tags=[...])
          → 标签名 → [(tag_id, kb_id)] 解析（查缓存）
          → 组装 mentioned_items 调 knowledge-search
          → 若解析失败/无结果 → 自动降级为不带标签的全库检索（不报错）
      → Langfuse tool span 记录：请求的 tags、实际生效的 mentioned_items
  → 引用/命中照常返回（标签命中时 SSE citations 照旧）
```

### 3.2 关键决策

| 决策点 | 选择 | 理由 |
|---|---|---|
| Agent 怎么知道有哪些标签 | **注入工具描述**（build_agent 时拉缓存） | 省一次工具往返；agno 每请求构建 Agent，天然支持动态描述 |
| 备选 `weknora_list_tags` 工具 | 不做（V1） | 多一轮 LLM 往返；标签池小且稳定 |
| 多 KB 同名标签 | name → 所有匹配的 (tag_id, kb_id) 都作为 mentioned_items 传入 | WeKnora 按 (tag_id, kb_id) 精确解析，传多个不会错杀 |
| 标签缓存 | 进程内 TTL 缓存 5 分钟；KB 列表刷新时连带刷新 | 标签池低频变动，避免每次检索多打两个接口 |
| 标签检索失败/零命中 | 降级全库检索 + 在 tool span 里记 WARNING | 不阻塞对话主流程，与现有降级策略一致 |
| 开关 | `.env` 的 `WEKNORA_TAGS_ENABLED=true` | 可一键回到纯全库检索 |

### 3.3 工具签名（改动后）

```python
async def weknora_search(query: str, match_count: int = 5,
                         tags: list[str] | None = None) -> str:
    """在 WeKnora 知识库中检索文档片段。

    tags: 可选的知识库标签名列表（如 ["数据库", "运维手册"]）。
    当问题明确属于某个标签领域时传入，可显著缩小范围、提高命中质量；
    拿不准就不要传。可用标签见工具说明。
    """
```

系统提示词同步追加一条规则：
「检索工具的可用标签已在工具说明中列出；问题领域与某标签明显对应时传入 tags 参数。」

## 4. 改动清单

| 文件 | 改动 |
|---|---|
| `backend/app/weknora_client.py` | 新增 `list_all_tags(kb_ids)`、`TagCache`（TTL 5min）；`search()` 增加 `tags` 参数并组装 `mentioned_items`；降级逻辑 |
| `backend/app/agent.py` | build_agent 时取缓存标签，动态拼进工具 docstring；SYSTEM_PROMPT 加规则 |
| `backend/app/config.py` | 新增 `WEKNORA_TAGS_ENABLED`、`WEKNORA_TAG_CACHE_TTL` |
| `backend/tests/test_weknora_client.py` | 新增：mentioned_items 组装、同名标签多 KB、缓存 TTL、降级路径 |
| `README.md` | 用法说明补充 |

前端不需要改（引用展示不受影响）。

## 5. 测试计划

1. **单测**（pytest）：tag→mentioned_items 组装正确；同名标签跨 KB 全部传入；
   缓存过期刷新；标签不存在/接口失败时降级为无标签检索
2. **E2E**：重启 backend 后
   - 问「昆仑数据库的慢查询阈值是多少」→ 观察工具调用是否带 tags=["数据库"]（Langfuse span 里确认）
   - 问一个标签外的问题 → 确认不传 tags、全库检索正常
   - 关掉 `WEKNORA_TAGS_ENABLED` → 行为回到纯全库

## 5.5 存量行为不变性保证

两种分支的明确行为（2026-12-19 与需求方确认）：

| 分支 | 范围 | 搜索模式 | 与现业务关系 |
|---|---|---|---|
| Agent 不传 tags | 全库 | 混合 | **完全等于现状**，请求体不变 |
| Agent 传 tags | 标签文档集 | 混合（同模式） | 新增，仅 Agent 判断领域明显匹配时触发 |

tags 改变的是检索**范围**而非搜索**模式**（混合检索两个分支都用）。三重保障：

1. SYSTEM_PROMPT 约束「拿不准就不要传 tags」——默认走存量模式
2. 参数完全可选（`tags: list[str] | None = None`），None 时不组装 mentioned_items
3. 总开关 `WEKNORA_TAGS_ENABLED=false` 时不注入标签，Agent 感知不到该参数

## 6. 搜索模式兼容性（2026-12-19 实测）

标签限定与搜索模式**正交**——标签解析发生在召回之前（tag → 文档 ID 集合，
SQL 层 `WHERE knowledge_id IN (...)`），与向量/关键词匹配方式随意组合。
已实测：混合 ✅ / 纯关键词 ✅ / 纯向量 ✅ / +rerank ✅。

注意：
1. 标签限定路径自动放宽召回阈值（`DisableRecallThresholds=true`），无需额外配置
2. `mentioned_items` 中 `(tag_id, kb_id)` 必须成对正确（标签按 KB 隔离）
3. `rerank` 参数是 RerankOptions 对象（`{}`），传布尔会 400；本工具不使用该字段
4. 跨 KB 检索要求同一 embedding 模型（WeKnora 既有约束）

因此工具实现保持默认混合检索即可，tags 参数不引入模式切换。

## 7. 明确不做（V1 范围外）

- 前端标签多选框（显式指定标签给 Agent）
- chunk 级标签过滤（WeKnora 文档型 KB 的 chunk tag_id 实际为空，FAQ 才用）
- FAQ 优先过滤、标签自动新建（auto-tag 只从已有池选，保持现状）
- 标签改名/删除的实时失效（TTL 5 分钟内容忍）
