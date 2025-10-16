# 平台 RPA 指南（首批）

- 通用结构：登录 → 报名/澄清 → 购标/下载 → 上传 → 回执。
- 记录要点：选择器、等待条件、重试与兜底、截图与日志字段。
- 合规约束：遵循《爬虫与RPA合规政策》，不得绕过风控与加密。

首批 Playbook：
- 中国政府采购网（中央）订阅/聚合：`ccgp_central.md`
- 上海市政府采购网（直辖市样板）：`shanghai_zfcg.md`
- 广东省政府采购/公共资源（华南样板）：`guangdong_zfcg.md`
- 北京市公共资源交易平台（华北样板）：`beijing_ggzy.md`

运行清单与命名规范：
- 截图：`<platform>/<step>_<YYYYMMDD-HHMMSS>_<status>.png`。
- 附件：`<bidId>/<phase>/<originalName>.<ext>`，保留平台校验哈希。
- 日志：结构化字段见各平台“日志字段”章节，统一入库。
