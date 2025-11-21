# 测试策略

- 单元：数据模型与规则校验。
- 集成：文档生成、预算导入导出、门禁规则、API 过滤器（validation_status、平台、状态、预算、日期范围）。
- 端到端：RPA 提交流程（沙箱平台）。详见 [E2E Playwright Tests](./e2e-playwright-tests.md)
- 合规：敏感词、隐私脱敏与权限回归。
- 合约：API 端点行为验证（查询参数、错误处理、响应格式）。

