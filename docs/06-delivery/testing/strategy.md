# 测试策略

## 测试类型

- **单元测试** (Unit): 数据模型与规则校验
- **集成测试** (Integration): 文档生成、预算导入导出、门禁规则、API 过滤器（validation_status、平台、状态、预算、日期范围）
- **端到端测试** (E2E): 完整用户旅程验证（沙箱平台）。详见 [E2E Playwright Tests](./e2e-playwright-tests.md)
- **合规测试** (Compliance): 敏感词、隐私脱敏与权限回归
- **合约测试** (Contract): API 端点行为验证（查询参数、错误处理、响应格式）

## 冒烟测试策略 (Smoke Testing)

**目的**: 快速验证系统核心功能完整性，用于 CI/CD 流水线快速反馈

**冒烟测试集**: 8 个关键 E2E 用户旅程标记为 `@pytest.mark.smoke`

**测试清单**:
1. `test_create_subscription_and_receive_notification` - 订阅创建与通知
2. `test_subscription_filtering_and_logic` - 订阅过滤与 AND 逻辑 (FR-011)
3. `test_template_selection_and_generation` - 文档生成工作流
4. `test_document_generation_performance` - 文档生成 SLA 验证 (<30s)
5. `test_review_assignment_and_parallel_workflow` - 并行评审工作流
6. `test_approval_gates_enforcement` - 审批门控强制执行 (FR-024)
7. `test_rpa_submission_successful_flow` - RPA 提交成功流程
8. `test_rpa_2fa_human_intervention` - RPA 2FA 人工介入

**执行方式**:
```bash
# 仅运行冒烟测试（需要前端运行）
RUN_E2E=1 PYTHONPATH=src pytest -m "e2e and smoke" -v

# 预期前端地址: http://localhost:5173
# 预期后端地址: http://localhost:8000
```

**CI/CD 集成**:
- 冒烟测试通过环境变量 `RUN_E2E=1` 门控
- 仅在前端部署可用时执行
- 预期执行时间: ~5-8 分钟（8 个测试）
- 失败立即停止后续部署流程

**当前状态** (MVP):
⚠️ 前端未实现 - 冒烟测试将跳过直到前端可用（预期行为）

