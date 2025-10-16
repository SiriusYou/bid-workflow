# Orchestration Architecture

**Status**: Design Phase
**Last Updated**: 2025-10-16
**Owner**: System Architecture Team

## Purpose

This document defines the complete async job orchestration architecture that coordinates:
- Opportunity aggregation (APScheduler cron jobs)
- Deadline extraction and validation (Celery async tasks)
- Manual review workflows (state machine + notifications)
- RPA submission coordination (Celery task chains)

**Design Goals**:
- Address 4 critical gaps identified in Phase 1.2 (reviewer assignment, state transitions, notification sequencing, SLA enforcement)
- Ensure ≥80% automation success rate with human-in-loop fallback
- Meet SLA requirements: 24h screening, 48h review, T-1d submission
- Provide full audit trail and idempotency guarantees

---

## 1. Celery/APScheduler Task Routing

### 1.1 APScheduler Cron Jobs (Periodic Tasks)

```python
# Configuration in apscheduler_config.py

CRON_JOBS = [
    {
        'id': 'aggregate_opportunities',
        'func': 'tasks.aggregation:aggregate_all_platforms',
        'trigger': 'cron',
        'minute': '*/30',  # Every 30 minutes
        'max_instances': 1,
        'coalesce': True,  # Skip if previous run still active
        'misfire_grace_time': 300,  # 5-minute grace period
    },
    {
        'id': 'monitor_deadlines',
        'func': 'tasks.monitoring:check_approaching_deadlines',
        'trigger': 'cron',
        'hour': '*/1',  # Every hour
        'max_instances': 1,
    },
    {
        'id': 'check_sla_breaches',
        'func': 'tasks.monitoring:check_sla_compliance',
        'trigger': 'cron',
        'minute': '*/15',  # Every 15 minutes
        'max_instances': 1,
    },
    {
        'id': 'send_daily_digest',
        'func': 'tasks.notifications:send_email_digest',
        'trigger': 'cron',
        'hour': '8',  # 8:00 AM daily
        'timezone': 'Asia/Shanghai',
    },
]
```

**Job Responsibilities**:

1. **`aggregate_opportunities`** (every 30 min):
   - Polls 4 pilot platforms: CCGP Central, Shanghai ZFCG, Guangdong ZFCG, Beijing GGZY
   - Deduplicates by notice ID + source + SHA256 hash
   - Creates `tender` records in OPPORTUNITY_DISCOVERED state
   - **Triggers**: `extract_deadlines.delay(tender_id)` for each new opportunity

2. **`monitor_deadlines`** (every hour):
   - Scans all `tender` records with deadlines in [T-3d, T-1d, T-4h] windows
   - **Triggers**: `send_calendar_reminder.delay(tender_id, offset)` for each approaching deadline

3. **`check_sla_breaches`** (every 15 min):
   - Queries for tasks exceeding SLA thresholds:
     - Screening: 24h since `created_at`
     - Review: 48h since `review_started_at`
     - Submission: T-1d before `submission_deadline`
   - **Triggers**: `send_escalation_notification.delay(tender_id, sla_type, breach_duration)`

4. **`send_daily_digest`** (8:00 AM daily):
   - Aggregates yesterday's activity: new opportunities, pending reviews, completed submissions
   - Sends email digest via Alibaba Cloud DirectMail to subscribed users

### 1.2 Celery Async Task Chains

```python
# Task definitions in tasks/extraction.py, tasks/notifications.py, tasks/submission.py

@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def extract_deadlines(self, tender_id: int):
    """
    Phase 1: Extract deadlines from tender notice using hybrid approach.

    Workflow:
    1. Fetch tender PDF/HTML from MinIO/S3
    2. Run dateparser + custom Chinese regex (THRESHOLD_AUTO_ACCEPT = 0.85)
    3. If confidence >= 0.85: Update tender.state = DEADLINES_CONFIRMED
    4. If confidence < 0.85: Update tender.state = AWAITING_MANUAL_REVIEW
    5. Log audit trail: action = 'deadline_extraction', confidence scores

    Triggers:
    - If manual review required: send_review_notification.delay(tender_id)
    - If auto-confirmed: queue_registration_task.apply_async(tender_id, eta=deadline - 24h)
    """
    try:
        extractor = DeadlineExtractor()
        results = extractor.extract(tender_id)

        if extractor.requires_manual_review(results):
            # Gap 2 fix: Explicit state transition
            update_tender_state(tender_id, TenderState.AWAITING_MANUAL_REVIEW)
            # Gap 1 fix: Trigger reviewer assignment (see Section 2.2)
            send_review_notification.delay(tender_id, review_type='deadline_extraction')
        else:
            update_tender_state(tender_id, TenderState.DEADLINES_CONFIRMED)
            # Schedule next phase: Registration task 24h before deadline
            submission_deadline = results['submission'].datetime
            queue_registration_task.apply_async(
                args=[tender_id],
                eta=submission_deadline - timedelta(hours=24)
            )

        log_audit_event(tender_id, 'deadline_extraction', results)

    except Exception as exc:
        self.retry(exc=exc, countdown=exponential_backoff(self.request.retries))


@shared_task(bind=True, max_retries=2, default_retry_delay=30)
def send_review_notification(self, tender_id: int, review_type: str):
    """
    Phase 2: Send multi-channel notification to assigned reviewer.

    Workflow:
    1. Assign reviewer based on strategy (see Section 2.2.1)
    2. Create review_task record with SLA deadline = now + 2h (for deadline review)
    3. Send notifications via channels based on urgency (see Section 1.3)
    4. Log audit trail: action = 'review_notification_sent', reviewer_id, channels

    Gap 3 fix: Concrete notification sequencing (see Section 1.3)
    Gap 4 fix: Explicit 2h SLA for manual deadline review sub-phase
    """
    try:
        # Gap 1 fix: Reviewer assignment logic
        reviewer = assign_reviewer(tender_id, review_type)

        # Gap 4 fix: Set explicit SLA for manual deadline review
        sla_deadline = datetime.utcnow() + timedelta(hours=2)
        review_task = create_review_task(
            tender_id=tender_id,
            reviewer_id=reviewer.id,
            review_type=review_type,
            sla_deadline=sla_deadline,
            state=ReviewState.PENDING
        )

        # Gap 3 fix: Multi-channel notification sequencing
        send_dingtalk_alert(reviewer, tender_id, review_type, sla_deadline)
        send_email_notification(reviewer, tender_id, review_type, sla_deadline)

        log_audit_event(tender_id, 'review_notification_sent', {
            'reviewer_id': reviewer.id,
            'review_type': review_type,
            'sla_deadline': sla_deadline.isoformat(),
            'channels': ['dingtalk', 'email']
        })

    except Exception as exc:
        self.retry(exc=exc)


@shared_task(bind=True, max_retries=1, default_retry_delay=60)
def queue_registration_task(self, tender_id: int):
    """
    Phase 3: Queue RPA registration task for confirmed opportunity.

    Workflow:
    1. Verify tender.state == DEADLINES_CONFIRMED
    2. Fetch platform credentials from Vault
    3. Queue platform-specific RPA task (Shanghai/Guangdong/Beijing)
    4. Handle stateful pause for 2FA (see Section 3.2)

    Platform routing:
    - CCGP Central: Skip (aggregation-only, no registration)
    - Shanghai ZFCG: rpa_shanghai_register.delay(tender_id)
    - Guangdong ZFCG: rpa_guangdong_register.delay(tender_id) + operator_standby_alert
    - Beijing GGZY: rpa_beijing_register.delay(tender_id)
    """
    try:
        tender = get_tender(tender_id)
        if tender.state != TenderState.DEADLINES_CONFIRMED:
            raise ValueError(f"Tender {tender_id} not in DEADLINES_CONFIRMED state")

        platform = tender.source_platform

        if platform == 'ccgp_central':
            # Aggregation-only platform, no registration needed
            update_tender_state(tender_id, TenderState.READY_FOR_PREPARATION)
            return

        elif platform == 'shanghai_zfcg':
            rpa_shanghai_register.delay(tender_id)

        elif platform == 'guangdong_zfcg':
            # Priority 3: High-risk CA cert, send operator standby alert
            send_dingtalk_alert(operator_group, tender_id, 'ca_cert_standby', eta='T-30min')
            rpa_guangdong_register.delay(tender_id)

        elif platform == 'beijing_ggzy':
            rpa_beijing_register.delay(tender_id)

        log_audit_event(tender_id, 'registration_queued', {'platform': platform})

    except Exception as exc:
        self.retry(exc=exc)


@shared_task(bind=True, max_retries=2, default_retry_delay=300)
def rpa_shanghai_register(self, tender_id: int):
    """
    Platform-specific RPA task: Shanghai ZFCG registration with stateful pause for 2FA.

    Workflow:
    1. Load credentials from Vault
    2. Launch Playwright browser with storage_state (session reuse)
    3. Navigate to login page
    4. Detect 2FA prompt (SMS/OTP)
    5. If 2FA detected: Pause state to Redis + send DingTalk alert (3min SLA)
    6. Wait for operator input via API endpoint
    7. Resume from state and complete registration
    8. Save receipt screenshot to MinIO

    See: docs/05-automation/rpa/platform_playbooks/shanghai_zfcg.md
    """
    from playwright.sync_api import sync_playwright

    try:
        # Load tender record from database (moved inside try for retry on transient DB failures)
        tender = get_tender(tender_id)

        # Load credentials from Vault
        credentials = vault_client.get_secret(f'rpa/shanghai_zfcg/{tender.enterprise_id}')

        # Launch browser with Playwright context manager (required for lifecycle management)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False)
            context = browser.new_context(storage_state=credentials.get('storage_state'))
            page = context.new_page()

            try:
                # Navigate to login
                page.goto('https://zfcg.sh.gov.cn/login')
                page.fill('#username', credentials['username'])
                page.fill('#password', credentials['password'])
                page.click('button:has-text("登录")')

                # Detect 2FA prompt
                if page.locator('#sms-code-input').is_visible(timeout=5000):
                    # Stateful pause for 2FA
                    pause_state = {
                        'tender_id': tender_id,
                        'platform': 'shanghai_zfcg',
                        'step': 'sms_code_entry',
                        'browser_state': context.storage_state(),
                        'timestamp': datetime.utcnow().isoformat()
                    }
                    redis_client.setex(f'rpa_pause:{tender_id}', 180, json.dumps(pause_state))  # 3min TTL

                    # Send DingTalk alert to operator
                    send_dingtalk_alert(
                        operator_group,
                        tender_id,
                        'sms_code_required',
                        message=f"SMS code needed for Shanghai ZFCG bid {tender_id}. Respond within 3 min.",
                        actions=[{'text': 'Enter Code', 'url': f'/api/rpa/resume/{tender_id}'}]
                    )

                    # Wait for operator input (blocking with 3min timeout)
                    sms_code = wait_for_operator_input(tender_id, timeout=180)

                    # Resume from state
                    page.fill('#sms-code-input', sms_code)
                    page.click('button:has-text("验证")')

                # Wait for successful login
                page.wait_for_selector('nav:has-text("我的项目")', timeout=20000)

                # Navigate to project search and register
                page.goto(f'https://zfcg.sh.gov.cn/projects/{tender.external_id}')
                page.click('button:has-text("报名")')

                # Save receipt screenshot
                screenshot_path = f'screenshots/{tender.platform}/{tender_id}_registration_{datetime.now().strftime("%Y%m%d_%H%M%S")}.png'
                page.screenshot(path=screenshot_path)
                upload_to_minio(screenshot_path, f'rpa-receipts/{screenshot_path}')

                # Update tender state
                update_tender_state(tender_id, TenderState.REGISTERED)
                log_audit_event(tender_id, 'rpa_registration_success', {'platform': 'shanghai_zfcg'})

            except TimeoutError as timeout_exc:
                # Capture error screenshot INSIDE with block (browser still alive)
                try:
                    error_screenshot = f'screenshots/errors/{tender_id}_timeout_{datetime.now().strftime("%Y%m%d_%H%M%S")}.png'
                    page.screenshot(path=error_screenshot)
                    upload_to_minio(error_screenshot, f'rpa-errors/{error_screenshot}')
                    logger.error(f"Timeout error screenshot saved: {error_screenshot}")
                except Exception as screenshot_exc:
                    logger.warning(f"Failed to capture timeout screenshot: {screenshot_exc}")

                # Operator did not respond within 3min SLA
                log_audit_event(tender_id, 'rpa_registration_timeout', {'reason': 'operator_sla_breach'})
                send_escalation_notification.delay(tender_id, 'rpa_operator_timeout', duration='3min')
                raise timeout_exc

            except Exception as inner_exc:
                # Capture error screenshot INSIDE with block (browser still alive)
                try:
                    error_screenshot = f'screenshots/errors/{tender_id}_error_{datetime.now().strftime("%Y%m%d_%H%M%S")}.png'
                    page.screenshot(path=error_screenshot)
                    upload_to_minio(error_screenshot, f'rpa-errors/{error_screenshot}')
                    logger.error(f"Error screenshot saved: {error_screenshot}")
                except Exception as screenshot_exc:
                    logger.warning(f"Failed to capture error screenshot: {screenshot_exc}")

                # Re-raise to trigger outer exception handler
                raise inner_exc

            finally:
                browser.close()

    except Exception as exc:
        # Original exception preserved, retry logic executes
        logger.error(f"RPA registration failed for tender {tender_id}: {exc}")
        self.retry(exc=exc, countdown=exponential_backoff(self.request.retries))
```

### 1.3 Notification Sequencing Decision Matrix

**Gap 3 Fix**: Concrete event timeline with channel selection based on urgency and phase.

| Event Type | Urgency | DingTalk | Email | Calendar | Timing | Escalation |
|-----------|---------|----------|-------|----------|--------|------------|
| **New opportunity discovered** | Low | ❌ | ✅ (daily digest) | ❌ | T+0 (aggregated in 8AM digest) | None |
| **Manual deadline review required** | High | ✅ | ✅ | ❌ | T+0min (immediate) | T+2h if no response |
| **Review task assigned** | Medium | ✅ | ✅ | ❌ | T+5min (allow page load) | T+1h if not opened |
| **Deadline approaching (T-2d)** | Low | ❌ | ✅ | ✅ | T-2d 9:00 AM | None |
| **Deadline approaching (T-1d)** | Medium | ✅ | ✅ | ✅ | T-1d 9:00 AM | None |
| **Deadline approaching (T-4h)** | High | ✅ | ❌ | ✅ | T-4h | T-2h second alert |
| **RPA 2FA pause (SMS/captcha)** | Critical | ✅ | ❌ | ❌ | T+0min (immediate) | T+3min operator SLA |
| **SLA breach detected** | Critical | ✅ | ✅ | ❌ | T+0min (immediate) | T+30min management alert |
| **Submission receipt received** | Low | ❌ | ✅ | ❌ | T+0 (daily digest) | None |

**Channel Selection Logic**:

```python
def select_notification_channels(event_type: str, urgency: str) -> list[str]:
    """
    Select notification channels based on event type and urgency.

    Rules:
    - CRITICAL urgency: DingTalk only (real-time, <5min)
    - HIGH urgency: DingTalk + Calendar (if deadline-related)
    - MEDIUM urgency: DingTalk + Email
    - LOW urgency: Email only (daily digest aggregation)
    """
    if urgency == 'critical':
        return ['dingtalk']
    elif urgency == 'high':
        channels = ['dingtalk']
        if 'deadline' in event_type:
            channels.append('calendar')
        return channels
    elif urgency == 'medium':
        return ['dingtalk', 'email']
    else:  # low
        return ['email']
```

---

## 2. Reviewer UX State Machine

**Gap 2 Fix**: Complete state machine with all transitions defined, including exit states after manual review.

### 2.1 Review Task States

```python
# Enum definition in models/review.py

class ReviewState(str, Enum):
    """
    Review task lifecycle states.

    Terminal states: CONFIRMED, ESCALATED
    Recoverable states: PENDING, IN_PROGRESS, EDITED
    """
    PENDING = 'pending'              # Initial state after assignment
    IN_PROGRESS = 'in_progress'      # Reviewer has opened the task
    EDITED = 'edited'                # Reviewer made changes, awaiting confirmation
    CONFIRMED = 'confirmed'          # Review complete, changes accepted (TERMINAL)
    REJECTED = 'rejected'            # Review complete, opportunity discarded (TERMINAL)
    ESCALATED = 'escalated'          # SLA breach, escalated to manager (TERMINAL)
```

### 2.2 State Transition Rules

```mermaid
stateDiagram-v2
    [*] --> PENDING: Review assigned

    PENDING --> IN_PROGRESS: Reviewer opens task
    PENDING --> ESCALATED: SLA breach (2h timeout)

    IN_PROGRESS --> EDITED: Reviewer edits deadlines
    IN_PROGRESS --> CONFIRMED: Reviewer confirms without changes
    IN_PROGRESS --> REJECTED: Reviewer marks as invalid/duplicate
    IN_PROGRESS --> ESCALATED: SLA breach (2h timeout from assignment)

    EDITED --> CONFIRMED: Reviewer confirms changes
    EDITED --> IN_PROGRESS: Reviewer reverts changes
    EDITED --> ESCALATED: SLA breach (2h timeout from assignment)

    CONFIRMED --> [*]: Trigger next workflow phase
    REJECTED --> [*]: Archive opportunity
    ESCALATED --> [*]: Management intervention
```

### 2.2.1 Reviewer Assignment Logic

**Gap 1 Fix**: Define how reviewers are assigned when `requires_manual_review = True` is triggered.

**Assignment Strategy**: **Round-Robin with Workload Balancing**

```python
def assign_reviewer(tender_id: int, review_type: str) -> User:
    """
    Assign reviewer using round-robin with workload balancing.

    Strategy:
    1. Filter eligible reviewers: role = 'reviewer', active = True
    2. Further filter by review_type specialization (e.g., 'deadline_extraction' → users with 'bid_manager' or 'reviewer' role)
    3. Query current workload: Count of review_tasks in [PENDING, IN_PROGRESS, EDITED] states per reviewer
    4. Select reviewer with lowest active task count
    5. If tied, use round-robin index (stored in Redis: 'reviewer_assignment_index')

    Fallback:
    - If no eligible reviewers found: Escalate to admin immediately
    - If all reviewers exceed threshold (>5 active tasks): Send DingTalk alert to hire more reviewers
    """
    eligible_reviewers = User.query.filter(
        User.role.in_(['reviewer', 'bid_manager']),
        User.active == True
    ).all()

    if not eligible_reviewers:
        send_escalation_notification.delay(tender_id, 'no_reviewers_available', severity='critical')
        raise ValueError("No eligible reviewers available")

    # Query current workload
    workload = {}
    for reviewer in eligible_reviewers:
        active_count = ReviewTask.query.filter(
            ReviewTask.reviewer_id == reviewer.id,
            ReviewTask.state.in_([ReviewState.PENDING, ReviewState.IN_PROGRESS, ReviewState.EDITED])
        ).count()
        workload[reviewer.id] = active_count

    # Select reviewer with minimum workload
    min_workload = min(workload.values())
    candidates = [r for r in eligible_reviewers if workload[r.id] == min_workload]

    if len(candidates) == 1:
        return candidates[0]
    else:
        # Tie-breaker: Round-robin
        index = redis_client.incr('reviewer_assignment_index') % len(candidates)
        return candidates[index]
```

**SLA Enforcement** (Gap 4 Fix):

```python
# In tasks/monitoring.py

def check_review_sla_compliance():
    """
    Check for review tasks exceeding 2h SLA for manual deadline review.

    Escalation rules:
    - T+2h: Send DingTalk alert to reviewer + manager
    - T+3h: Auto-reassign to next available reviewer
    - T+4h: Escalate to admin for manual intervention
    """
    overdue_tasks = ReviewTask.query.filter(
        ReviewTask.state.in_([ReviewState.PENDING, ReviewState.IN_PROGRESS, ReviewState.EDITED]),
        ReviewTask.sla_deadline < datetime.utcnow()
    ).all()

    for task in overdue_tasks:
        breach_duration = (datetime.utcnow() - task.sla_deadline).total_seconds() / 3600

        if breach_duration >= 4:
            # 4h breach: Escalate to admin
            update_review_state(task.id, ReviewState.ESCALATED)
            send_escalation_notification.delay(
                task.tender_id,
                'review_sla_breach_critical',
                reviewer_id=task.reviewer_id,
                breach_duration='4h'
            )

        elif breach_duration >= 3:
            # 3h breach: Auto-reassign
            new_reviewer = assign_reviewer(task.tender_id, task.review_type)
            update_review_task(task.id, reviewer_id=new_reviewer.id, sla_deadline=datetime.utcnow() + timedelta(hours=2))
            send_review_notification.delay(task.tender_id, task.review_type)

        elif breach_duration >= 2:
            # 2h breach: Alert reviewer + manager
            send_escalation_notification.delay(
                task.tender_id,
                'review_sla_breach_warning',
                reviewer_id=task.reviewer_id,
                breach_duration='2h'
            )
```

### 2.3 API Endpoints for Reviewer Actions

```python
# In api/routes/review.py

@router.post('/review/{tender_id}/confirm')
def confirm_review(tender_id: int, edits: dict):
    """
    Endpoint for reviewer to confirm deadline extraction (with or without edits).

    State transition: IN_PROGRESS/EDITED → CONFIRMED

    Workflow:
    1. Validate reviewer has permission (assigned to this review task)
    2. Apply edits to tender deadlines (if provided)
    3. Update review_task.state = CONFIRMED
    4. Update tender.state = DEADLINES_CONFIRMED
    5. Trigger next phase: queue_registration_task.delay(tender_id)
    6. Log audit trail
    """
    review_task = get_review_task(tender_id)

    if review_task.reviewer_id != current_user.id:
        raise PermissionError("Not assigned to this review task")

    if edits:
        apply_deadline_edits(tender_id, edits)
        update_review_state(review_task.id, ReviewState.EDITED)

    update_review_state(review_task.id, ReviewState.CONFIRMED)
    update_tender_state(tender_id, TenderState.DEADLINES_CONFIRMED)

    # Trigger next workflow phase
    tender = get_tender(tender_id)
    queue_registration_task.apply_async(
        args=[tender_id],
        eta=tender.submission_deadline - timedelta(hours=24)
    )

    log_audit_event(tender_id, 'review_confirmed', {
        'reviewer_id': current_user.id,
        'edits_applied': bool(edits)
    })

    return {'status': 'confirmed', 'tender_id': tender_id}


@router.post('/review/{tender_id}/reject')
def reject_review(tender_id: int, reason: str):
    """
    Endpoint for reviewer to reject opportunity as invalid/duplicate.

    State transition: IN_PROGRESS → REJECTED

    Workflow:
    1. Validate reviewer has permission
    2. Update review_task.state = REJECTED
    3. Update tender.state = REJECTED (terminal state)
    4. Do NOT trigger next workflow phase
    5. Log audit trail with rejection reason
    """
    review_task = get_review_task(tender_id)

    if review_task.reviewer_id != current_user.id:
        raise PermissionError("Not assigned to this review task")

    update_review_state(review_task.id, ReviewState.REJECTED)
    update_tender_state(tender_id, TenderState.REJECTED)

    log_audit_event(tender_id, 'review_rejected', {
        'reviewer_id': current_user.id,
        'reason': reason
    })

    return {'status': 'rejected', 'tender_id': tender_id}
```

---

## 3. Task Reliability Patterns

### 3.1 Idempotency Guarantees

**Problem**: Tasks may be retried due to network failures, worker crashes, or manual re-execution. We must ensure idempotent behavior to prevent duplicate operations.

**Solution**: Use database-level idempotency keys and state checks.

```python
@shared_task(bind=True, max_retries=3)
def send_review_notification(self, tender_id: int, review_type: str, idempotency_key: str = None):
    """
    Idempotent notification task using database-level deduplication.

    Strategy:
    1. Generate idempotency_key: f"review_notification:{tender_id}:{review_type}"
    2. Check if notification already sent: SELECT FROM notifications WHERE idempotency_key = ?
    3. If exists: Return early (no-op)
    4. If not: Insert notification record, send via channels, commit transaction
    """
    if not idempotency_key:
        idempotency_key = f"review_notification:{tender_id}:{review_type}"

    # Check if notification already sent (within 24h window)
    existing = Notification.query.filter(
        Notification.idempotency_key == idempotency_key,
        Notification.created_at > datetime.utcnow() - timedelta(hours=24)
    ).first()

    if existing:
        logger.info(f"Notification {idempotency_key} already sent, skipping")
        return {'status': 'duplicate', 'notification_id': existing.id}

    # Create notification record (atomically with DB transaction)
    notification = Notification(
        tender_id=tender_id,
        type=review_type,
        idempotency_key=idempotency_key,
        channels=['dingtalk', 'email'],
        status='pending'
    )
    db.session.add(notification)
    db.session.commit()

    # Send via channels (external API calls)
    send_dingtalk_alert(...)
    send_email_notification(...)

    # Update status
    notification.status = 'sent'
    db.session.commit()

    return {'status': 'sent', 'notification_id': notification.id}
```

### 3.2 Retry Strategies

**Exponential Backoff**:

```python
def exponential_backoff(retry_count: int, base_delay: int = 60) -> int:
    """
    Calculate exponential backoff delay with jitter.

    Formula: min(base_delay * 2^retry_count + random(0, 30), 3600)

    Example:
    - Retry 0: 60s + jitter
    - Retry 1: 120s + jitter
    - Retry 2: 240s + jitter
    - Retry 3+: 3600s (max 1 hour)
    """
    import random
    delay = min(base_delay * (2 ** retry_count) + random.randint(0, 30), 3600)
    return delay
```

**Task-Specific Retry Policies**:

| Task Type | Max Retries | Retry Delay | Dead Letter Queue |
|----------|-------------|-------------|-------------------|
| `extract_deadlines` | 3 | Exponential (60s base) | Yes |
| `send_review_notification` | 2 | Linear (30s) | No (non-critical) |
| `rpa_shanghai_register` | 2 | Exponential (300s base) | Yes |
| `rpa_guangdong_register` | 1 | None (CA cert lockout risk) | Yes |
| `queue_registration_task` | 1 | Linear (60s) | Yes |

### 3.3 Dead Letter Queue Handling

**Purpose**: Capture failed tasks after all retries exhausted for manual investigation.

```python
# Celery configuration in celeryconfig.py

CELERY_TASK_ROUTES = {
    'tasks.extraction.*': {'queue': 'extraction', 'routing_key': 'extraction'},
    'tasks.notifications.*': {'queue': 'notifications', 'routing_key': 'notifications'},
    'tasks.submission.*': {'queue': 'submission', 'routing_key': 'submission'},
}

# Dead letter queue for each task queue
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_TASK_ACKS_LATE = True  # Acknowledge only after task completes

# Dead letter exchange configuration (in RabbitMQ/Redis)
BROKER_TRANSPORT_OPTIONS = {
    'deadLetterExchange': 'dlx',
    'deadLetterRoutingKey': 'dlq',
}
```

**DLQ Monitoring Dashboard**:

```python
# In api/routes/admin.py

@router.get('/admin/dlq')
def list_dead_letter_queue():
    """
    Admin endpoint to view failed tasks in dead letter queue.

    Returns:
    - Task ID, tender_id, task_name, error_message, retry_count, failed_at
    - Actions: Retry manually, Archive (mark as resolved), Escalate to dev team
    """
    dlq_tasks = DLQTask.query.order_by(DLQTask.failed_at.desc()).limit(100).all()

    return {
        'total_count': DLQTask.query.count(),
        'tasks': [
            {
                'id': task.id,
                'tender_id': task.tender_id,
                'task_name': task.task_name,
                'error_message': task.error_message,
                'retry_count': task.retry_count,
                'failed_at': task.failed_at.isoformat()
            }
            for task in dlq_tasks
        ]
    }


@router.post('/admin/dlq/{task_id}/retry')
def retry_dlq_task(task_id: int):
    """
    Manually retry a failed task from dead letter queue.

    Workflow:
    1. Fetch DLQTask record
    2. Extract original task args/kwargs
    3. Re-queue task with fresh retry counter
    4. Update DLQTask status = 'retried'
    """
    dlq_task = DLQTask.query.get(task_id)

    # Re-queue task
    task_func = getattr(tasks, dlq_task.task_name)
    task_func.apply_async(
        args=dlq_task.task_args,
        kwargs=dlq_task.task_kwargs
    )

    dlq_task.status = 'retried'
    db.session.commit()

    return {'status': 'retried', 'task_id': task_id}
```

---

## 4. Integration Points

### 4.1 FastAPI → Celery

```python
# In api/routes/tender.py

@router.post('/tender/upload')
async def upload_tender_notice(file: UploadFile):
    """
    API endpoint to manually upload tender notice PDF.

    Workflow:
    1. Validate file type (PDF/HTML/DOCX)
    2. Upload to MinIO/S3
    3. Create tender record in OPPORTUNITY_DISCOVERED state
    4. Trigger async extraction: extract_deadlines.delay(tender_id)
    """
    # Upload file
    file_path = await upload_to_minio(file, f'tender-notices/{file.filename}')

    # Create tender record
    tender = Tender(
        title=file.filename,
        source_platform='manual_upload',
        document_path=file_path,
        state=TenderState.OPPORTUNITY_DISCOVERED
    )
    db.session.add(tender)
    db.session.commit()

    # Trigger async extraction
    task = extract_deadlines.delay(tender.id)

    return {
        'tender_id': tender.id,
        'task_id': task.id,
        'status': 'processing'
    }
```

### 4.2 APScheduler → Celery

```python
# In apscheduler_jobs.py

def aggregate_all_platforms():
    """
    APScheduler cron job to aggregate opportunities from all platforms.

    Workflow:
    1. Call platform-specific aggregation functions
    2. For each new opportunity discovered: Trigger extract_deadlines.delay(tender_id)
    3. Log aggregation metrics: opportunities_discovered, duplicates_skipped
    """
    logger.info("Starting opportunity aggregation (30-min cron)")

    platforms = ['ccgp_central', 'shanghai_zfcg', 'guangdong_zfcg', 'beijing_ggzy']
    total_discovered = 0

    for platform in platforms:
        try:
            new_tenders = aggregate_platform_opportunities(platform)

            for tender_id in new_tenders:
                # Trigger async extraction for each new opportunity
                extract_deadlines.delay(tender_id)
                total_discovered += 1

        except Exception as e:
            logger.error(f"Aggregation failed for {platform}: {e}")
            send_dingtalk_alert(admin_group, None, 'aggregation_error', platform=platform, error=str(e))

    logger.info(f"Aggregation complete: {total_discovered} new opportunities")

    # Store metrics in Prometheus
    prometheus_client.gauge('opportunities_aggregated_total', total_discovered)
```

---

## 5. Acceptance Checkpoints

**Before 2025-10-31 Deadline**:

### 5.1 Functional Checkpoints

- [ ] **Checkpoint 1**: APScheduler 30-min cron successfully polls 4 platforms and creates tender records
- [ ] **Checkpoint 2**: Celery `extract_deadlines` task correctly branches based on confidence threshold (0.85)
- [ ] **Checkpoint 3**: Manual review notification sent via DingTalk + Email within 5min of low-confidence extraction
- [ ] **Checkpoint 4**: Reviewer can confirm/edit/reject deadlines via API, triggering correct state transitions
- [ ] **Checkpoint 5**: SLA breach detection (2h manual review timeout) triggers escalation alerts
- [ ] **Checkpoint 6**: RPA registration task successfully handles stateful pause for SMS/captcha (Shanghai platform)
- [ ] **Checkpoint 7**: Dead letter queue captures failed tasks and provides admin retry interface

### 5.2 Non-Functional Checkpoints

- [ ] **Performance**: API response <200ms (p95), Celery task execution <5s for extraction (p95)
- [ ] **Reliability**: ≥80% RPA automation success rate with human-in-loop fallback
- [ ] **Observability**: All tasks log audit events with actor, action, target, timestamp
- [ ] **Idempotency**: Notification tasks can be safely retried without duplicates

### 5.3 Integration Testing Scenarios

```yaml
scenario_1_happy_path:
  steps:
    - APScheduler aggregates new opportunity from CCGP Central
    - Celery extracts deadlines (confidence 0.92 → auto-confirm)
    - Tender state: OPPORTUNITY_DISCOVERED → DEADLINES_CONFIRMED
    - Registration task queued for T-24h before submission deadline
  expected_outcome: No manual review needed, workflow proceeds automatically

scenario_2_manual_review:
  steps:
    - Celery extracts deadlines (confidence 0.72 → requires review)
    - Tender state: OPPORTUNITY_DISCOVERED → AWAITING_MANUAL_REVIEW
    - DingTalk + Email notification sent to assigned reviewer (within 5min)
    - Reviewer confirms via API (edits clarification deadline)
    - Tender state: AWAITING_MANUAL_REVIEW → DEADLINES_CONFIRMED
    - Registration task queued
  expected_outcome: Human-in-loop review with 2h SLA, workflow resumes after confirmation

scenario_3_sla_breach:
  steps:
    - Manual review notification sent at T+0min
    - Reviewer does not respond by T+2h
    - Escalation alert sent to reviewer + manager via DingTalk
    - Still no response by T+3h
    - Task auto-reassigned to next available reviewer
    - New reviewer confirms within 1h
    - Workflow resumes
  expected_outcome: SLA enforcement with auto-reassignment, no workflow blockage

scenario_4_rpa_2fa_pause:
  steps:
    - RPA task for Shanghai platform starts
    - Detects SMS code prompt
    - Pauses state to Redis, sends DingTalk alert to operator (T+0min)
    - Operator enters SMS code via API within 2min
    - RPA resumes from state, completes registration
    - Receipt screenshot saved to MinIO
  expected_outcome: Stateful pause handles 2FA with <3min operator SLA

scenario_5_guangdong_ca_cert:
  steps:
    - RPA task for Guangdong platform queued
    - Operator standby alert sent at T-30min before submission window
    - RPA starts, prompts for CA PIN
    - Operator enters PIN manually (no retry allowed)
    - Registration succeeds
    - Receipt saved
  expected_outcome: High-risk CA cert handled with operator standby, no lockout

scenario_6_dlq_recovery:
  steps:
    - Celery task `rpa_beijing_register` fails after 2 retries (network timeout)
    - Task moved to dead letter queue
    - Admin views DLQ dashboard
    - Admin clicks "Retry" button
    - Task re-queued with fresh retry counter
    - Task succeeds on retry
  expected_outcome: Failed tasks captured in DLQ, manual recovery possible
```

---

## 6. Open Questions & Risks

### 6.1 Open Questions

1. **Q**: Should we implement circuit breaker pattern for external platform APIs (e.g., if Shanghai ZFCG is down for >30min, temporarily disable polling)?
   - **Recommendation**: Yes, implement circuit breaker with Redis-based state tracking. If 3 consecutive failures detected, open circuit for 30min.

2. **Q**: How to handle timezone differences for multi-region platforms (e.g., Beijing vs Shanghai deadline times)?
   - **Recommendation**: Store all deadlines in UTC in database, convert to Asia/Shanghai for display. Assume all platforms use Beijing Time (UTC+8) unless explicitly stated otherwise.

3. **Q**: Should DingTalk notifications support @mention for specific reviewers, or just group-level alerts?
   - **Recommendation**: Use @mention for critical alerts (manual review, SLA breach) to ensure visibility. Group alerts for low-priority events (daily digest).

### 6.2 Risks

| Risk | Severity | Mitigation |
|------|----------|------------|
| **Celery worker crashes during long-running RPA tasks** | HIGH | Enable `CELERY_TASK_ACKS_LATE = True` + store intermediate state to Redis for resume capability |
| **DingTalk rate limits exceeded during peak hours** | MEDIUM | Implement exponential backoff + queue batching (max 5 alerts/min per group) |
| **Guangdong CA cert lockout after PIN failure** | HIGH | Operator standby alert at T-30min + manual PIN entry only (no auto-retry) |
| **APScheduler overlap (30-min cron takes >30min to complete)** | LOW | Set `coalesce=True` + `max_instances=1` to skip overlapping runs |
| **Database connection pool exhaustion during peak load** | MEDIUM | Configure SQLAlchemy pool: `pool_size=20, max_overflow=10, pool_timeout=30` |

---

## 7. Metrics & Monitoring

**Prometheus Metrics to Implement**:

```python
# In tasks/__init__.py

from prometheus_client import Counter, Histogram, Gauge

# Task execution metrics
celery_task_total = Counter('celery_task_total', 'Total Celery tasks executed', ['task_name', 'status'])
celery_task_duration = Histogram('celery_task_duration_seconds', 'Celery task execution time', ['task_name'])
celery_task_retry_total = Counter('celery_task_retry_total', 'Total Celery task retries', ['task_name'])

# Workflow metrics
opportunities_aggregated_total = Counter('opportunities_aggregated_total', 'Total opportunities aggregated', ['platform'])
manual_review_required_total = Counter('manual_review_required_total', 'Total manual reviews required', ['review_type'])
sla_breach_total = Counter('sla_breach_total', 'Total SLA breaches', ['sla_type', 'severity'])
rpa_success_rate = Gauge('rpa_success_rate', 'RPA automation success rate', ['platform'])

# Notification metrics
notification_sent_total = Counter('notification_sent_total', 'Total notifications sent', ['channel', 'event_type'])
notification_latency = Histogram('notification_latency_seconds', 'Notification delivery latency', ['channel'])
```

**Grafana Dashboard Queries**:

1. **Opportunities Aggregated (30-day trend)**:
   ```promql
   sum(increase(opportunities_aggregated_total[1d])) by (platform)
   ```

2. **Manual Review Rate (percentage)**:
   ```promql
   sum(manual_review_required_total) / sum(opportunities_aggregated_total) * 100
   ```

3. **RPA Success Rate by Platform**:
   ```promql
   avg(rpa_success_rate) by (platform)
   ```

4. **SLA Compliance (screening phase)**:
   ```promql
   (1 - sum(sla_breach_total{sla_type="screening"}) / sum(opportunities_aggregated_total)) * 100
   ```

---

**Status**: Design complete, ready for implementation checkpoint validation before 2025-10-31.
