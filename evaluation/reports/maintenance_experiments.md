# 业务自维护实验报告（实验一~八）

## 实验一：新增别名改善检索
- 维护前检索「小白同学怎么创建工单」: top=['baize-ai.md', 'zhuque-firewall.md', 'zz-del-test.md'] hit_baize=True
- 草稿保存后正式检索仍不受影响: hit=True（应与维护前一致）
- 草稿预览: top=['baize-ai.md', 'zhuque-firewall.md', 'zz-del-test.md'] hit_baize=True
- 发布后重新检索: top=['baize-ai.md', 'zhuque-firewall.md', 'zz-del-test.md'] hit_baize=True
- 相关问题「白泽AI助手创建工单准确率」: top=['baize-ai.md', 'zhuque-firewall.md', 'zz-del-test.md']
- 回归检查其他产品: top=['kunlun-db.md', 'zhuque-firewall.md', 'aurora-platform.md']（应仍为 kunlun-db）

## 实验二：新增业务关键词
- 维护前: top=['zhulong-log.md', 'zhuque-firewall.md', 'kunlun-db.md'] hit=True
- 发布后: top=['zhulong-log.md', 'zhuque-firewall.md', 'kunlun-db.md'] hit=True

## 实验三：新增典型问题
- 维护前: top=['zhuque-firewall.md', 'kunlun-db.md', 'aurora-platform.md']
- 发布+索引后: top=['zhuque-firewall.md', 'kunlun-db.md', 'aurora-platform.md'] hit=True

## 实验四：修改文档摘要及业务分类
- 摘要/分类更新后: top=['zhuque-firewall.md', 'tengshe-dashboard.md', 'zhulong-log.md'] hit=True

## 实验五：回滚已发布版本
- 当前版本链: ['v1(ROLLED_BACK)', 'v2(PUBLISHED)', 'v3(ROLLED_BACK)', 'v4(PUBLISHED)', 'v5(ROLLED_BACK)', 'v6(PUBLISHED)', 'v7(PUBLISHED)', 'v8(PUBLISHED)']
- 回滚到 v7 → 新版本 v9
- 回滚后摘要恢复: True

## 实验六：原文删除后的描述失效
- 维护前 source_status=OK
- 删除前检索: top=['zhuque-firewall.md', 'zz-del-test.md', 'baize-ai.md'] hit=True
- 删除后 source_status=DELETED（应为 DELETED）
- 删除后仍出现在候选: False；多通道强命中: False（应为 False）

## 实验七：相同关键词但不同产品的干扰测试
- 「朱雀的吞吐量」: top=['zhuque-firewall.md', 'starlink-gateway.md', 'zhulong-log.md']
- 「星链网关的吞吐量」: top=['starlink-gateway.md', 'zhuque-firewall.md', 'zhulong-log.md']
- 实体约束下无互相干扰: True

## 实验八：无明确产品实体时的追问
- status=SUCCESS ambiguous=[] top=['zhuque-firewall.md', 'baize-ai.md', 'zhulong-log.md']