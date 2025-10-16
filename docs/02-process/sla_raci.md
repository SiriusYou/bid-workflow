# SLA 与 RACI（MVP）

> **Last Updated**: 2025-10-16
> **Related Documents**:
> - [Orchestration Architecture](../03-architecture/orchestration-architecture.md)
> - [Swimlane Workflow Diagram](../02-process/swimlane-workflow-diagram.md)
> - [Deadline Extraction Reference](../05-automation/deadline-extraction-reference-implementation.md)

## 概览 (Overview)

| 阶段 (Phase) | SLA 目标 (Target) | R (Responsible) | A (Accountable) | C (Consulted) | I (Informed) |
|--------------|-------------------|-----------------|-----------------|---------------|--------------|
| 筛查 (Screening) | **24h** | 爬虫/RPA, 审核人 | 投标经理 | 销售 | 管理层 |
| 报名购标 (Registration) | **24h** | RPA/采购 | 投标经理 | 财务 | 法务 |
| 准备与清单 (Preparation) | **48h** | 投标经理 | 管理层 | 技术/法务 | 财务 |
| 成本会决策 (Decision) | **24h** | 管理层 | 主管领导 | 技术/财务 | 法务 |
| 文档与预算 (Documentation) | **T-3d** | 技术/投标经理 | 部门负责人 | - | - |
| 审核 (Review) | **48h** | 各审核人 | 投标经理 | - | 阻塞项需升级 |
| 提交 (Submission) | **T-1d** | RPA/投标经理 | 投标经理 | - | - |
| 开标与归档 (Opening/Archive) | **24h** | 投标经理 | 管理层 | - | - |

---

## 阶段详细分解 (Phase Breakdown)

### 1. 筛查阶段 (Screening Phase)

**总体 SLA**: 24小时（从机会发现到截止日期确认）
**目标**: 80% 的文档在 30 分钟内自动确认，20% 需要人工审核在 2 小时内完成

#### 1.1 子阶段 (Sub-stages)

| 子阶段 | 持续时间 | 触发条件 | 输出 | RACI |
|--------|----------|----------|------|------|
| **1.1.1 机会发现** (Opportunity Discovery) | 0-30min | APScheduler 30-min cron | `tender` 记录 (state=OPPORTUNITY_DISCOVERED) | R: APScheduler, A: 系统管理员 |
| **1.1.2 截止日期提取** (Deadline Extraction) | <30s (p95) | `aggregate_opportunities()` 完成 | 提取结果 + 置信度分数 | R: Celery (`extract_deadlines`), A: 投标经理 |
| **1.1.3 自动确认** (Auto-Confirmation) | 即时 | 置信度 ≥ 0.85 | state=DEADLINES_CONFIRMED | R: 系统, A: 投标经理, I: 销售 |
| **1.1.4 人工审核** (Manual Review) | 0-2h (SLA: 2h) | 置信度 < 0.85 | state=DEADLINES_CONFIRMED/REJECTED | R: 审核人, A: 投标经理, C: 销售 |

#### 1.2 人工审核子阶段详细 SLA (Manual Review SLA Breakdown)

仅适用于需要人工审核的 20% 文档：

| 时间点 | 事件 | 责任人 | 动作 | 升级路径 |
|--------|------|--------|------|----------|
| **T+0** (提取完成) | 系统判定需要人工审核 | 系统 | state=AWAITING_MANUAL_REVIEW | - |
| **T+5min** | 首次通知 | 通知中心 | 钉钉 + 邮件通知审核人 | - |
| **T+30min** | 提醒通知 | 通知中心 | 钉钉提醒（如未开始） | - |
| **T+1h** | 警告通知 | 通知中心 | 钉钉警告 + 邮件抄送投标经理 | L1: 投标经理介入 |
| **T+2h** | **SLA 临界点** | 系统 | 自动升级 | L2: 自动重新分配 + 管理层通知 |
| **T+3h** | 强制重新分配 | 系统 | 分配给备份审核人 | L3: 管理层介入 |
| **T+4h** | 严重超时 | 系统 | 标记为 ESCALATED | L4: 紧急人工处理 |

#### 1.3 审核任务分配策略 (Review Task Assignment Strategy)

**轮询分配 (Round-Robin with Workload Balancing)**:

```python
# 伪代码: 审核人分配逻辑
def assign_reviewer(tender_id: int) -> int:
    """
    分配审核人，优先选择当前工作量最少的审核人。

    Returns: reviewer_user_id
    """
    # 获取所有活跃审核人（在线且未超负荷）
    active_reviewers = db.query(User).filter(
        User.role == 'reviewer',
        User.status == 'active',
        User.current_workload < MAX_CONCURRENT_REVIEWS  # 默认: 5
    ).all()

    if not active_reviewers:
        # 无可用审核人，升级给投标经理
        send_escalation_notification(tender_id, 'no_available_reviewers')
        return BID_MANAGER_USER_ID

    # 按当前工作量排序，选择最空闲的审核人
    sorted_reviewers = sorted(active_reviewers, key=lambda r: r.current_workload)
    selected_reviewer = sorted_reviewers[0]

    # 更新工作量计数
    db.query(User).filter(User.id == selected_reviewer.id).update({
        'current_workload': User.current_workload + 1
    })

    # 记录分配事件
    log_audit_event(
        tender_id=tender_id,
        actor_type='system',
        action='review_task_assigned',
        target_type='user',
        target_id=selected_reviewer.id,
        metadata={'workload': selected_reviewer.current_workload + 1}
    )

    return selected_reviewer.id
```

#### 1.4 筛查阶段 RACI 详细 (Detailed RACI for Screening)

| 任务 | R (执行者) | A (负责人) | C (咨询对象) | I (知情者) |
|------|-----------|-----------|--------------|-----------|
| 机会聚合 | APScheduler | 系统管理员 | - | 投标经理 |
| 截止日期提取 | Celery Worker | 投标经理 | - | 销售 |
| 自动确认 (80%) | 系统 | 投标经理 | - | 销售, 管理层 |
| 审核任务分配 | 系统 (轮询算法) | 投标经理 | - | 被分配审核人 |
| 人工审核执行 | 审核人 | 投标经理 | 销售 (如有业务问题) | 管理层 (超时时) |
| SLA 监控 | 系统 (Prometheus) | 投标经理 | - | 管理层 |
| 超时升级 | 系统 | 投标经理 | 管理层 | - |
| 重新分配 | 系统 (T+2h/T+3h) | 投标经理 | - | 原审核人, 新审核人 |

---

### 2. 报名购标阶段 (Registration Phase)

**总体 SLA**: 24小时（从截止日期确认到完成报名）
**触发时机**: 投标截止日期前 24 小时 (`queue_registration_task.apply_async(eta=T-24h)`)

#### 2.1 子阶段

| 子阶段 | 持续时间 | 触发条件 | RACI |
|--------|----------|----------|------|
| 报名准备 | 0-2h | state=DEADLINES_CONFIRMED | R: 投标经理, A: 投标经理 |
| RPA 报名 | 2-10min (自动) | T-24h 触发 | R: RPA/Playwright, A: 投标经理 |
| 2FA 处理 | 3min (如需) | 平台检测到 2FA | R: RPA 操作员, A: 投标经理 |
| 回执确认 | <5min | RPA 完成 | R: 系统, A: 投标经理, I: 财务 |

#### 2.2 报名阶段 RACI

| 任务 | R | A | C | I |
|------|---|---|---|---|
| 采购文件下载 | RPA | 投标经理 | - | 财务 |
| 保证金支付 | 财务/RPA | 投标经理 | 财务 | 法务 |
| 平台注册 | RPA | 投标经理 | - | - |
| 2FA 操作员响应 | RPA 操作员 | 投标经理 | - | - |
| 回执存档 | 系统 | 投标经理 | - | 法务 |

#### 2.3 报名阶段升级路径 (Registration Escalation)

| 场景 | 触发条件 | 升级动作 | 责任人 |
|------|----------|----------|--------|
| RPA 失败 (非 2FA) | 3 次重试后失败 | 人工介入通知 | 投标经理, RPA 操作员 |
| 2FA 超时 | 操作员 3min 内未响应 | 紧急通知备份操作员 | RPA 操作员, 投标经理 |
| CA 证书失败 | 健康检查失败 | 提前 30min 通知操作员待命 | RPA 操作员 |
| 保证金延迟 | T-12h 前未到账 | 财务加急处理 | 财务, 投标经理 |
| 临近截止未完成 | T-2h 前未完成报名 | 人工接管 + 管理层通知 | 投标经理, 管理层 |

---

### 3. 准备与清单阶段 (Preparation Phase)

**SLA**: 48h；R: 投标经理，A: 管理层，C: 技术/法务，I: 财务

#### 3.1 升级路径

| 场景 | 触发条件 | 升级动作 |
|------|----------|----------|
| 清单不完整 | T+36h 前未完成 50% | 技术负责人介入 |
| 资质缺失 | 发现关键资质缺失 | 法务紧急评估 |
| 预算超标 | 初步预算超标 >15% | 管理层决策会 |

---

### 4. 成本会决策阶段 (Decision Phase)

**SLA**: 24h；R: 管理层，A: 主管领导，C: 技术/财务，I: 法务

#### 4.1 升级路径

| 场景 | 触发条件 | 升级动作 |
|------|----------|----------|
| 决策延迟 | T+18h 前未完成 | 主管领导直接介入 |
| 意见分歧 | 技术/财务意见冲突 | 主管领导裁决 |
| 高风险项目 | 风险评分 ≥ 8 | 管理层集体讨论 |

---

### 5. 文档与预算阶段 (Documentation Phase)

**SLA**: 截止前 T-3d 完成初稿；R: 技术/投标经理，A: 部门负责人

#### 5.1 升级路径

| 场景 | 触发条件 | 升级动作 |
|------|----------|----------|
| 初稿延迟 | T-3.5d 前未完成 | 部门负责人介入 |
| 模板缺失 | 关键模板不可用 | 投标经理紧急协调 |
| 变量填充错误 | 自动检测到空字段 | 技术负责人审查 |

---

### 6. 审核阶段 (Review Phase)

**SLA**: 48h；R: 各审核人，A: 投标经理，阻塞项需升级

#### 6.1 审核类型与 SLA

| 审核类型 | SLA | R | 阻塞条件 |
|----------|-----|---|----------|
| 技术审核 | 24h | 技术负责人 | 技术方案不合规 |
| 法务审核 | 24h | 法务 | 合同条款风险 |
| 财务审核 | 24h | 财务 | 预算不合理 |
| 合规审核 | 12h | 合规专员 | 资质不符 |

#### 6.2 审核状态转移 (Review State Transitions)

```
PENDING → IN_PROGRESS → EDITED → CONFIRMED/REJECTED/ESCALATED
```

**状态说明**:
- **PENDING**: 已分配，等待审核人开始
- **IN_PROGRESS**: 审核人已开始审阅
- **EDITED**: 审核人提出批注/修改建议
- **CONFIRMED**: 审核人确认通过
- **REJECTED**: 审核人拒绝（阻塞项）
- **ESCALATED**: 超时或争议，升级给投标经理

#### 6.3 审核阶段升级路径

| 场景 | 触发条件 | 升级动作 | 责任人 |
|------|----------|----------|--------|
| 审核超时 | T+24h 前单个审核未完成 | 钉钉警告 + 投标经理介入 | 投标经理 |
| 阻塞项争议 | 审核人标记 REJECTED | 立即通知投标经理 + 技术负责人会议 | 投标经理, 技术负责人 |
| 多轮修改 | 同一审核人 3 次 EDITED | 投标经理协调面对面讨论 | 投标经理 |
| 临近截止 | T-2d 前审核未全部完成 | 管理层紧急协调 | 管理层 |

---

### 7. 提交阶段 (Submission Phase)

**SLA**: 截止前 T-1d；R: RPA/投标经理，A: 投标经理

#### 7.1 升级路径

| 场景 | 触发条件 | 升级动作 |
|------|----------|----------|
| 上传失败 | RPA 3 次重试失败 | 人工接管 + 投标经理通知 |
| 2FA 阻塞 | T-4h 前 2FA 未解决 | 备份操作员待命 |
| 回执缺失 | 提交后 15min 无回执 | 平台客服联系 + 人工确认 |
| 临近截止 | T-30min 前未提交成功 | 紧急人工提交 + 管理层通知 |

---

### 8. 开标与归档阶段 (Opening & Archive Phase)

**SLA**: 24h 归档；R: 投标经理，A: 管理层

#### 8.1 升级路径

| 场景 | 触发条件 | 升级动作 |
|------|----------|----------|
| 归档延迟 | 开标后 30h 前未归档 | 管理层提醒 |
| 文档缺失 | 关键文档未上传 | 投标经理补充 |

---

## 升级矩阵总览 (Escalation Matrix Overview)

| 级别 | 触发时间 | 通知方式 | 责任人 | 动作 |
|------|----------|----------|--------|------|
| **L0 (正常)** | - | 正常通知 | 执行人 | 正常执行 |
| **L1 (警告)** | SLA 50%-70% | 钉钉警告 | 执行人 + 负责人 | 加速处理 |
| **L2 (临界)** | SLA 70%-90% | 钉钉 + 邮件 | 负责人 + 管理层 | 优先处理 + 资源协调 |
| **L3 (超时)** | SLA 90%-100% | 紧急通知 | 管理层 | 强制重新分配/人工接管 |
| **L4 (严重)** | SLA >100% | 全员通知 | 管理层 + 主管领导 | 紧急处理 + 事后复盘 |

---

## SLA 监控与指标 (SLA Monitoring & Metrics)

### Prometheus 查询示例

**筛查阶段自动确认率**:
```promql
sum(rate(deadline_extraction_auto_confirmed_total[1h])) /
sum(rate(deadline_extraction_attempts_total[1h])) * 100
```
**目标**: ≥ 80%

**人工审核 SLA 合规率**:
```promql
sum(rate(manual_review_completed_within_sla_total[1h])) /
sum(rate(manual_review_started_total[1h])) * 100
```
**目标**: ≥ 95%

**RPA 提交成功率**:
```promql
sum(rate(rpa_submission_success_total[1h])) /
sum(rate(rpa_submission_attempts_total[1h])) * 100
```
**目标**: ≥ 80%

### Grafana 告警规则

1. **筛查超时**: 任何 tender 在 AWAITING_MANUAL_REVIEW 状态超过 2h → 钉钉警告
2. **审核阻塞**: 任何 tender 在审核阶段 REJECTED 状态超过 4h → 管理层通知
3. **提交失败**: RPA 提交失败 3 次 → 投标经理紧急通知
4. **2FA 超时**: 任何 2FA 暂停超过 3min → 备份操作员通知

---

## 附录：角色定义 (Appendix: Role Definitions)

| 角色 | 英文 | 职责 | 最大并发任务数 |
|------|------|------|----------------|
| 投标经理 | Bid Manager | 项目整体协调，SLA 监督 | 无限制 |
| 审核人 | Reviewer | 人工审核截止日期/文档 | 5 |
| RPA 操作员 | RPA Operator | 2FA 处理，CA 证书操作 | 3 |
| 技术负责人 | Tech Lead | 技术方案审核 | 10 |
| 法务 | Legal | 合同条款审核 | 10 |
| 财务 | Finance | 预算审核，保证金支付 | 10 |
| 管理层 | Management | 决策，升级处理 | 无限制 |
| 系统管理员 | System Admin | APScheduler/Celery 维护 | - |

---

**版本历史** (Version History):
- 2025-10-16: 新增详细筛查阶段分解、升级路径、RACI 细化（与 orchestration-architecture.md 集成）
- 2025-01-15: 初始版本（高层次 SLA/RACI 概览）

