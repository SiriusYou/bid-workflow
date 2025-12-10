# Changelog

## [Unreleased]

### 功能 (Features)

#### 新增 (Added)
- **T090b: 验证状态筛选器** (Validation Status Filter)
  - 新增 `validation_status` 查询参数：`valid` (排除 validation_failed) / `failed` (仅 validation_failed)
  - 独立于 `status` 筛选器，可组合使用（FR-031）
  - 前端：OpportunityDashboard 新增"验证状态"下拉筛选
  - 后端：GET `/v1/opportunities?validation_status=...` 支持
  - URL 深度链接：筛选状态同步至查询参数 (`?validation_status=valid|failed`)
  - 测试覆盖：集成测试 + 合约测试（5 个场景）

### 治理 (Governance)

#### 新增 (Added)
- **工程治理宪章 v1.0.0** (`docs/07-project/engineering-constitution.md`)
  - 6 项核心原则：测试优先开发（强制）、代码质量标准、用户体验一致性、性能与SLA合规、安全与合规优先、可观测性与审计追踪
  - 技术标准：技术栈约束、服务边界、数据库/API标准
  - 开发工作流：红-绿-重构、质量门禁、"最多3次尝试"规则
  - 治理规范：修订流程、合规审查、运行时指南
  - 批准日期：2025-10-08
- **实施计划模板** (`docs/07-project/templates/IMPLEMENTATION_PLAN.md`)
  - 复杂功能的分阶段实施进度跟踪器
  - 临时文件（本地创建，完成后删除）

#### 变更 (Changed)
- `CLAUDE.md`：在开发指南章节添加正式宪章引用
- `docs/README.md`：在文档索引中添加 engineering-constitution.md 和 templates/ 条目

---

## 0.1.0 (MVP 初始化)

建立文档骨架与核心模板。

