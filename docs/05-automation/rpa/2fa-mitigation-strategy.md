# 2FA Mitigation Strategy

**Status**: Design Phase - Implementation Ready
**Last Updated**: 2025-10-16
**Owner**: RPA Automation Team

## Purpose

This document defines the complete 2FA (Two-Factor Authentication) mitigation strategy for the 4 pilot platforms in the bid workflow system. It formalizes the platform-specific authentication approaches, stateful pause mechanisms, operator intervention protocols, and fallback strategies to achieve ≥80% automation success rate.

**Scope**:
- Platform-specific authentication patterns and 2FA types
- Stateful pause MVP implementation with Redis-based state persistence
- Operator intervention triggers and SLA requirements
- Session management and credential vault integration
- Health check procedures for high-risk platforms (Guangdong CA cert)
- Fallback strategies and escalation paths

---

## 1. Platform Authentication Matrix

### 1.1 Summary Table

| Platform | Priority | 2FA Type | Automation Coverage | Human-in-Loop SLA | Lockout Risk | Session Reuse |
|----------|----------|----------|---------------------|-------------------|--------------|---------------|
| **CCGP Central** | P1 | None (captcha only) | 95% | 5min (captcha detection) | None | N/A (read-only) |
| **Shanghai ZFCG** | P2 | SMS/OTP/CA cert (multi-option) | 85% | 3min (SMS/captcha) | Low | 24h cookie |
| **Beijing GGZY** | P2 | SMS + slider captcha | 80% | 3min (dual 2FA) | Low | 12h session |
| **Guangdong ZFCG** | P3 | CA cert (MANDATORY) | 60% | Operator standby (T-30min) | **HIGH** (1 PIN retry) | 8h cert session |

### 1.2 Priority Tier Definitions

**Priority 1 (P1) - High Automation, Low Risk**:
- Target: ≥90% automation success rate
- Characteristics: No 2FA or simple detection-based fallback
- SLA: <5min operator response for edge cases
- Platforms: CCGP Central

**Priority 2 (P2) - Moderate Automation, Stateful Pause**:
- Target: ≥80% automation success rate
- Characteristics: SMS/OTP/slider captcha with stateful pause MVP
- SLA: <3min operator response for 2FA input
- Platforms: Shanghai ZFCG, Beijing GGZY

**Priority 3 (P3) - Operator-Assisted, High Risk**:
- Target: ≥60% automation success rate
- Characteristics: CA certificate with lockout risk (1 PIN retry limit)
- SLA: Operator standby alert at T-30min before submission
- Platforms: Guangdong ZFCG

---

## 2. Stateful Pause MVP Architecture

### 2.1 Redis State Persistence Schema

**Purpose**: Store RPA execution state when 2FA detected, allowing operator to resume from exact point after providing credentials.

```yaml
# Redis key format: rpa_pause:{tender_id}
# TTL: 180 seconds (3 minutes)

rpa_pause:12345:
  tender_id: 12345
  platform: "shanghai_zfcg"
  step: "sms_code_entry"
  browser_state:
    cookies: [...]
    localStorage: {...}
    sessionStorage: {...}
  context_state:
    storage_state: "base64_encoded_playwright_state"
  metadata:
    paused_at: "2025-10-16T10:30:45Z"
    operator_notified: true
    notification_channels: ["dingtalk", "sms"]
    timeout_at: "2025-10-16T10:33:45Z"  # 3min SLA
  resume_parameters:
    sms_input_selector: "#sms-code-input"
    submit_button_selector: "button:has-text('验证')"
    success_indicator: "nav:has-text('我的项目')"
```

### 2.2 State Pause Workflow

```mermaid
sequenceDiagram
    participant RPA as RPA Worker (Playwright)
    participant Redis as Redis State Store
    participant DingTalk as DingTalk API
    participant Operator as Human Operator
    participant API as Resume API Endpoint

    RPA->>RPA: Detect 2FA prompt (SMS/captcha)
    RPA->>Redis: SETEX rpa_pause:{tender_id} 180 {state}
    RPA->>DingTalk: Send alert with tender_id + platform
    DingTalk->>Operator: Notification + Action Button
    RPA->>RPA: Poll Redis for resume signal (every 5s)

    alt Operator responds within 3min
        Operator->>API: POST /api/rpa/resume/{tender_id} {sms_code}
        API->>Redis: SET rpa_resume:{tender_id} {sms_code}
        RPA->>Redis: GET rpa_resume:{tender_id}
        RPA->>RPA: Resume from browser state
        RPA->>RPA: Fill SMS code + submit
        RPA->>RPA: Wait for success indicator
        RPA->>Redis: DEL rpa_pause:{tender_id}
    else Timeout (3min)
        Redis->>Redis: Key expires (TTL=0)
        RPA->>RPA: Timeout detected
        RPA->>DingTalk: Send escalation alert
        RPA->>RPA: Save error screenshot
        RPA->>RPA: Move task to Dead Letter Queue
    end
```

### 2.3 Implementation Code Example

```python
# In tasks/submission.py

import redis
import json
from datetime import datetime, timedelta

redis_client = redis.Redis(host='localhost', port=6379, db=0)

def pause_for_2fa(tender_id: int, platform: str, browser_context, step: str, selectors: dict):
    """
    Pause RPA execution and wait for operator input.

    Args:
        tender_id: Unique tender identifier
        platform: Platform name (shanghai_zfcg, beijing_ggzy)
        browser_context: Playwright browser context with current state
        step: Current step name (sms_code_entry, captcha_solve)
        selectors: Dict with input_selector, submit_selector, success_selector

    Returns:
        operator_input: SMS code or captcha solution provided by operator

    Raises:
        TimeoutError: If operator does not respond within 3min SLA
    """
    # Serialize browser state
    storage_state = browser_context.storage_state()

    # Create pause state
    pause_state = {
        'tender_id': tender_id,
        'platform': platform,
        'step': step,
        'context_state': {
            'storage_state': storage_state
        },
        'metadata': {
            'paused_at': datetime.utcnow().isoformat(),
            'operator_notified': False,
            'timeout_at': (datetime.utcnow() + timedelta(seconds=180)).isoformat()
        },
        'resume_parameters': selectors
    }

    # Store in Redis with 3min TTL
    redis_client.setex(
        f'rpa_pause:{tender_id}',
        180,  # 3 minutes
        json.dumps(pause_state)
    )

    # Send DingTalk notification
    send_dingtalk_alert(
        group='rpa_operators',
        tender_id=tender_id,
        platform=platform,
        step=step,
        message=f"🔐 2FA Required: {platform} bid {tender_id} needs {step}. Respond within 3 min.",
        actions=[{
            'text': 'Enter Code',
            'url': f'https://bidflow.example.com/rpa/resume/{tender_id}'
        }]
    )

    # Mark notification sent
    pause_state['metadata']['operator_notified'] = True
    redis_client.setex(f'rpa_pause:{tender_id}', 180, json.dumps(pause_state))

    # Poll for operator input (every 5 seconds, max 36 iterations = 180s)
    for attempt in range(36):
        time.sleep(5)

        # Check for resume signal
        resume_key = f'rpa_resume:{tender_id}'
        operator_input = redis_client.get(resume_key)

        if operator_input:
            # Operator provided input, decode and return
            operator_input = operator_input.decode('utf-8')
            redis_client.delete(resume_key)
            redis_client.delete(f'rpa_pause:{tender_id}')

            logger.info(f"[RPA Pause] Operator input received for tender {tender_id} after {attempt * 5}s")
            return operator_input

    # Timeout: Operator did not respond within 3min SLA
    redis_client.delete(f'rpa_pause:{tender_id}')
    logger.error(f"[RPA Pause] Timeout: No operator response for tender {tender_id} within 180s")

    # Send escalation notification
    send_escalation_notification.delay(
        tender_id,
        'rpa_operator_timeout',
        platform=platform,
        step=step,
        breach_duration='3min'
    )

    raise TimeoutError(f"Operator did not respond within 3min SLA for tender {tender_id}")


# Resume API endpoint
@router.post('/api/rpa/resume/{tender_id}')
def resume_rpa_task(tender_id: int, request: ResumeRequest):
    """
    API endpoint for operator to provide 2FA input (SMS code, captcha solution).

    Request body:
    {
        "input_type": "sms_code" | "captcha_solution",
        "input_value": "123456" | "ABCD1234"
    }

    Workflow:
    1. Validate tender_id and check pause state exists in Redis
    2. Store operator input in rpa_resume:{tender_id} key
    3. RPA worker will poll and detect this key, then resume execution
    4. Return success response to operator
    """
    # Validate pause state exists
    pause_state = redis_client.get(f'rpa_pause:{tender_id}')
    if not pause_state:
        raise HTTPException(status_code=404, detail="No paused RPA task found for this tender")

    # Store operator input
    redis_client.setex(
        f'rpa_resume:{tender_id}',
        180,  # Same TTL as pause state
        request.input_value
    )

    # Log audit event
    log_audit_event(tender_id, 'rpa_operator_input', {
        'operator_id': current_user.id,
        'input_type': request.input_type,
        'timestamp': datetime.utcnow().isoformat()
    })

    return {'status': 'success', 'message': 'RPA task will resume shortly'}
```

---

## 3. Platform-Specific Implementation Guides

### 3.1 CCGP Central (Priority 1) - Captcha Detection Only

**Authentication Flow**:
```yaml
auth_type: read_only_service_account
2fa_type: none
captcha_detection: conditional
automation_coverage: 95%
```

**Implementation**:

```python
# In tasks/aggregation.py

@shared_task(bind=True, max_retries=3)
def aggregate_ccgp_central(self):
    """
    CCGP Central aggregation with captcha detection fallback.

    Strategy:
    - Read-only service account (minimal privileges)
    - No 2FA required, but captcha may appear randomly
    - Exponential backoff on captcha detection: 1m/5m/15m
    """
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()

            # Navigate to subscription feed
            page.goto('https://www.ccgp.gov.cn/cggg/dfgg/index.htm')

            # Check for captcha
            if page.locator('#captcha-image').is_visible(timeout=3000):
                logger.warning("[CCGP] Captcha detected, triggering human intervention")

                # Take screenshot
                screenshot_path = f'screenshots/ccgp/captcha_{datetime.now().strftime("%Y%m%d_%H%M%S")}.png'
                page.screenshot(path=screenshot_path)

                # Send DingTalk alert
                send_dingtalk_alert(
                    group='rpa_operators',
                    tender_id=None,
                    platform='ccgp_central',
                    step='captcha_solve',
                    message=f"🔒 Captcha detected on CCGP Central. Screenshot: {screenshot_path}",
                    actions=[{
                        'text': 'View Screenshot',
                        'url': f'https://bidflow.example.com/screenshots/{screenshot_path}'
                    }]
                )

                # Retry with exponential backoff
                raise CaptchaDetectedError("Captcha detected on CCGP Central")

            # Proceed with aggregation
            opportunities = parse_opportunity_list(page)

            for opp in opportunities:
                create_tender_record(opp, source='ccgp_central')

            browser.close()
            logger.info(f"[CCGP] Aggregated {len(opportunities)} opportunities")

    except CaptchaDetectedError as exc:
        self.retry(exc=exc, countdown=exponential_backoff(self.request.retries, base_delay=60))
    except Exception as exc:
        self.retry(exc=exc)
```

**Selectors**:
```yaml
ccgp_central_selectors:
  captcha_image: "#captcha-image"
  captcha_input: "input[name='captcha']"
  opportunity_list: "ul.vT-srch-result-list-bid li"
  title: "a[title]"
  deadline: "span.td-date"
```

**Fallback Strategy**:
- Captcha detection triggers exponential backoff retry (1m/5m/15m)
- After 3 retries: Send escalation alert to admin, skip this aggregation cycle
- Next 30-min cron will retry automatically

---

### 3.2 Shanghai ZFCG (Priority 2) - Multi-Option 2FA

**Authentication Flow**:
```yaml
auth_type: enterprise_account_with_operator
2fa_options:
  - sms_otp
  - hardware_token  # CA cert USB key
  - software_ca_cert
preferred_2fa: sms_otp  # Stateful pause MVP
automation_coverage: 85%
operator_sla: 3min
```

**Implementation**:

```python
# In tasks/submission.py

@shared_task(bind=True, max_retries=2)
def rpa_shanghai_register(self, tender_id: int):
    """
    Shanghai ZFCG registration with stateful pause for SMS/OTP.

    Workflow:
    1. Load credentials from Vault
    2. Launch browser with storage_state (session reuse if available)
    3. Navigate to login page
    4. Fill username + password
    5. Detect 2FA prompt (SMS/CA cert)
    6. If SMS: Pause state + wait for operator input (3min SLA)
    7. Resume from state and complete registration
    8. Save receipt screenshot
    """
    from playwright.sync_api import sync_playwright

    try:
        # Load tender record from database (moved inside try for retry on transient DB failures)
        tender = get_tender(tender_id)

        # Load credentials
        credentials = vault_client.get_secret(f'rpa/shanghai_zfcg/{tender.enterprise_id}')

        # Launch browser with Playwright context manager (required for lifecycle management)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            storage_state = credentials.get('storage_state', None)
            context = browser.new_context(storage_state=storage_state) if storage_state else browser.new_context()
            page = context.new_page()

            # Navigate to login
            page.goto('https://zfcg.sh.gov.cn/login')

            # Check if already logged in (session reuse)
            if page.locator('nav:has-text("我的项目")').is_visible(timeout=5000):
                logger.info(f"[Shanghai] Session reused for tender {tender_id}, skipping login")
            else:
                # Perform login
                page.fill('#username', credentials['username'])
                page.fill('#password', credentials['password'])
                page.click('button:has-text("登录")')

                # Detect 2FA prompt
                if page.locator('#sms-code-input').is_visible(timeout=5000):
                    logger.info(f"[Shanghai] SMS code prompt detected for tender {tender_id}")

                    # Pause for operator input
                    selectors = {
                        'input_selector': '#sms-code-input',
                        'submit_selector': 'button:has-text("验证")',
                        'success_selector': 'nav:has-text("我的项目")'
                    }
                    sms_code = pause_for_2fa(tender_id, 'shanghai_zfcg', context, 'sms_code_entry', selectors)

                    # Resume: Fill SMS code and submit
                    page.fill('#sms-code-input', sms_code)
                    page.click('button:has-text("验证")')

                    # Wait for successful login
                    page.wait_for_selector('nav:has-text("我的项目")', timeout=20000)

                    # Save session state for next time (24h validity)
                    new_storage_state = context.storage_state()
                    vault_client.update_secret(
                        f'rpa/shanghai_zfcg/{tender.enterprise_id}',
                        {'storage_state': new_storage_state}
                    )

                elif page.locator('button:has-text("CA证书登录")').is_visible(timeout=3000):
                    # CA cert option detected, but we prefer SMS - retry without session reuse
                    logger.warning(f"[Shanghai] CA cert prompt detected, retrying without session state")
                    raise ValueError("CA cert login not supported, retry with fresh session")

            # Navigate to project and register
            page.goto(f'https://zfcg.sh.gov.cn/projects/{tender.external_id}')
            page.click('button:has-text("报名")')

            # Wait for confirmation
            page.wait_for_selector('div:has-text("报名成功")', timeout=30000)

            # Save receipt screenshot
            screenshot_path = f'screenshots/shanghai/{tender_id}_registration_{datetime.now().strftime("%Y%m%d_%H%M%S")}.png'
            page.screenshot(path=screenshot_path)
            upload_to_minio(screenshot_path, f'rpa-receipts/{screenshot_path}')

            # Update tender state
            update_tender_state(tender_id, TenderState.REGISTERED)
            log_audit_event(tender_id, 'rpa_registration_success', {'platform': 'shanghai_zfcg'})

            browser.close()

    except TimeoutError:
        # Operator did not respond within 3min SLA
        logger.error(f"[Shanghai] Operator timeout for tender {tender_id}")
        raise
    except Exception as exc:
        logger.error(f"[Shanghai] Registration failed for tender {tender_id}: {exc}")
        self.retry(exc=exc, countdown=exponential_backoff(self.request.retries, base_delay=300))
```

**Selectors**:
```yaml
shanghai_zfcg_selectors:
  login:
    username: "#username"
    password: "#password"
    submit: "button:has-text('登录')"

  2fa_detection:
    sms_prompt: "#sms-code-input"
    ca_cert_prompt: "button:has-text('CA证书登录')"
    hardware_token_prompt: "button:has-text('USBKEY登录')"

  sms_entry:
    input: "#sms-code-input"
    submit: "button:has-text('验证')"
    success: "nav:has-text('我的项目')"

  registration:
    project_search: "input[placeholder='项目编号/名称']"
    register_button: "button:has-text('报名')"
    confirmation: "div:has-text('报名成功')"
```

**Session Reuse Strategy**:
- Playwright `storage_state` saved to Vault after successful login
- Valid for 24 hours (platform-specific cookie expiration)
- On next execution: Load `storage_state` and check if already logged in
- If session expired: Perform fresh login with 2FA

**Fallback Strategy**:
- SMS code timeout (3min): Escalate to manager, move to DLQ
- Max 2 retries with 5-min exponential backoff
- If both retries fail: Mark as requiring manual intervention

---

### 3.3 Beijing GGZY (Priority 2) - Dual 2FA (SMS + Captcha)

**Authentication Flow**:
```yaml
auth_type: unified_identity_authentication
2fa_type: dual_factor  # SMS + slider/click captcha
automation_coverage: 80%
operator_sla: 3min
```

**Implementation**:

```python
# In tasks/submission.py

@shared_task(bind=True, max_retries=2)
def rpa_beijing_register(self, tender_id: int):
    """
    Beijing GGZY registration with dual 2FA handling.

    Workflow:
    1. Login with username + password
    2. Handle SMS verification (stateful pause)
    3. Handle slider/click captcha (stateful pause)
    4. Complete registration

    Note: Both 2FA factors must be handled sequentially
    """
    from playwright.sync_api import sync_playwright

    try:
        # Load tender record from database (moved inside try for retry on transient DB failures)
        tender = get_tender(tender_id)

        credentials = vault_client.get_secret(f'rpa/beijing_ggzy/{tender.enterprise_id}')

        # Launch browser with Playwright context manager (required for lifecycle management)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            storage_state = credentials.get('storage_state', None)
            context = browser.new_context(storage_state=storage_state) if storage_state else browser.new_context()
            page = context.new_page()

            # Navigate to login
            page.goto('https://ggzy.beijing.gov.cn/login')

            # Check session reuse
            if not page.locator('nav:has-text("我的项目")').is_visible(timeout=5000):
                # Perform login
                page.fill('#username', credentials['username'])
                page.fill('#password', credentials['password'])
                page.click('button:has-text("登录")')

                # Factor 1: SMS verification
                if page.locator('#sms-code-input').is_visible(timeout=5000):
                    logger.info(f"[Beijing] SMS prompt detected for tender {tender_id}")

                    selectors = {
                        'input_selector': '#sms-code-input',
                        'submit_selector': 'button:has-text("下一步")',
                        'success_selector': '#captcha-container'  # Proceed to captcha after SMS
                    }
                    sms_code = pause_for_2fa(tender_id, 'beijing_ggzy', context, 'sms_code_entry', selectors)

                    page.fill('#sms-code-input', sms_code)
                    page.click('button:has-text("下一步")')

                # Factor 2: Slider/click captcha
                if page.locator('#captcha-slider').is_visible(timeout=5000):
                    logger.info(f"[Beijing] Slider captcha detected for tender {tender_id}")

                    # Take screenshot for operator
                    screenshot_path = f'screenshots/beijing/captcha_{tender_id}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.png'
                    page.screenshot(path=screenshot_path)
                    upload_to_minio(screenshot_path, f'rpa-captcha/{screenshot_path}')

                    # Pause for operator to solve captcha
                    selectors = {
                        'input_selector': None,  # No input, operator solves directly
                        'submit_selector': None,
                        'success_selector': 'nav:has-text("我的项目")'
                    }

                    # Send alert with screenshot link
                    send_dingtalk_alert(
                        group='rpa_operators',
                        tender_id=tender_id,
                        platform='beijing_ggzy',
                        step='captcha_solve',
                        message=f"🧩 Slider captcha required for Beijing GGZY bid {tender_id}. View screenshot and solve manually.",
                        actions=[{
                            'text': 'View Screenshot',
                            'url': f'https://bidflow.example.com/screenshots/{screenshot_path}'
                        }, {
                            'text': 'Mark Solved',
                            'url': f'https://bidflow.example.com/api/rpa/resume/{tender_id}'
                        }]
                    )

                    # Wait for operator to mark as solved (polling)
                    _ = pause_for_2fa(tender_id, 'beijing_ggzy', context, 'captcha_solve', selectors)

                    # Wait for successful login
                    page.wait_for_selector('nav:has-text("我的项目")', timeout=20000)

                    # Save session state
                    new_storage_state = context.storage_state()
                    vault_client.update_secret(
                        f'rpa/beijing_ggzy/{tender.enterprise_id}',
                        {'storage_state': new_storage_state}
                    )

            # Navigate to project and register
            page.goto(f'https://ggzy.beijing.gov.cn/projects/{tender.external_id}')
            page.click('button:has-text("报名")')

            # Wait for confirmation
            page.wait_for_selector('div:has-text("报名成功")', timeout=30000)

            # Save receipt
            screenshot_path = f'screenshots/beijing/{tender_id}_registration_{datetime.now().strftime("%Y%m%d_%H%M%S")}.png'
            page.screenshot(path=screenshot_path)
            upload_to_minio(screenshot_path, f'rpa-receipts/{screenshot_path}')

            update_tender_state(tender_id, TenderState.REGISTERED)
            log_audit_event(tender_id, 'rpa_registration_success', {'platform': 'beijing_ggzy'})

            browser.close()

    except TimeoutError:
        logger.error(f"[Beijing] Operator timeout for tender {tender_id}")
        raise
    except Exception as exc:
        logger.error(f"[Beijing] Registration failed for tender {tender_id}: {exc}")
        self.retry(exc=exc, countdown=exponential_backoff(self.request.retries, base_delay=300))
```

**Selectors**:
```yaml
beijing_ggzy_selectors:
  login:
    username: "#username"
    password: "#password"
    submit: "button:has-text('登录')"

  2fa_sms:
    prompt: "#sms-code-input"
    input: "#sms-code-input"
    submit: "button:has-text('下一步')"

  2fa_captcha:
    slider: "#captcha-slider"
    click_prompt: "#captcha-click-area"
    success: "nav:has-text('我的项目')"

  registration:
    project_search: "input[placeholder='项目编号']"
    register_button: "button:has-text('报名')"
    confirmation: "div:has-text('报名成功')"
```

**Session Reuse Strategy**:
- Valid for 12 hours (shorter than Shanghai due to security policy)
- Session expires if no activity for >2 hours
- Always check session validity before starting registration flow

**Fallback Strategy**:
- If both SMS + captcha required: Sequential handling, total SLA = 6min (3min per factor)
- If either factor times out: Escalate and retry after 5min
- Max 2 retries, then move to DLQ

---

### 3.4 Guangdong ZFCG (Priority 3) - CA Certificate (High Risk)

**Authentication Flow**:
```yaml
auth_type: ca_certificate_mandatory
2fa_type: ca_cert_pin  # Hardware USB key + PIN entry
automation_coverage: 60%
operator_sla: standby_alert_T-30min
lockout_risk: HIGH  # 1 PIN retry limit before card lockout
```

**CRITICAL CONSTRAINTS**:
- **PIN Retry Limit = 1**: Only ONE incorrect PIN attempt allowed before CA card permanently locks
- **No Auto-Retry**: RPA MUST NOT auto-retry PIN entry - manual operator entry ONLY
- **Pre-Validation Required**: Health check before submission window to verify CA cert readability
- **Operator Standby**: Alert operator at T-30min before submission window to be available

**Implementation**:

```python
# In tasks/submission.py

@shared_task(bind=True, max_retries=1)  # Note: max_retries=1 (no PIN auto-retry)
def rpa_guangdong_register(self, tender_id: int):
    """
    Guangdong ZFCG registration with operator-assisted CA cert.

    CRITICAL: This task has max_retries=1 to prevent CA card lockout.
    Operator MUST be standing by at T-30min before submission.

    Workflow:
    1. Send operator standby alert at T-30min
    2. At submission time: Launch browser
    3. Pre-validation health check: Verify CA cert USB key detected
    4. Navigate to login page
    5. Click "CA证书登录" button (triggers native middleware)
    6. Wait for operator to manually enter PIN on hardware device
    7. Poll for login success (max 5min)
    8. Complete registration
    """
    from playwright.sync_api import sync_playwright

    try:
        tender = get_tender(tender_id)

        # Step 1: Send operator standby alert at T-30min before submission
        submission_window_start = tender.submission_deadline - timedelta(hours=1)
        if datetime.utcnow() < submission_window_start - timedelta(minutes=30):
            # Schedule operator standby alert
            send_dingtalk_alert.apply_async(
                kwargs={
                    'group': 'rpa_operators',
                    'tender_id': tender_id,
                    'platform': 'guangdong_zfcg',
                    'step': 'ca_cert_standby',
                    'message': f"⚠️ STANDBY REQUIRED: Guangdong ZFCG bid {tender_id} submission starts in 30min. CA cert operator MUST be available.",
                    'actions': [{
                        'text': 'Acknowledge',
                        'url': f'https://bidflow.example.com/api/rpa/acknowledge/{tender_id}'
                    }]
                },
                eta=submission_window_start - timedelta(minutes=30)
            )
            logger.info(f"[Guangdong] Operator standby alert scheduled for tender {tender_id} at T-30min")

        # Step 2: At submission time, perform registration
        credentials = vault_client.get_secret(f'rpa/guangdong_zfcg/{tender.enterprise_id}')

        # Launch browser with Playwright context manager (required for lifecycle management)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context()
            page = context.new_page()

            # Step 3: Pre-validation health check
            logger.info(f"[Guangdong] Starting CA cert health check for tender {tender_id}")
            page.goto('https://gdgpo.czt.gd.gov.cn/ca-check')

            if not page.locator('div:has-text("CA证书已就绪")').is_visible(timeout=10000):
                logger.error(f"[Guangdong] CA cert health check FAILED for tender {tender_id}")
                send_dingtalk_alert(
                    group='rpa_operators',
                    tender_id=tender_id,
                    platform='guangdong_zfcg',
                    step='ca_cert_health_check_failed',
                    message=f"❌ CA cert health check FAILED for Guangdong ZFCG bid {tender_id}. Verify USB key is connected and drivers installed.",
                    actions=[{
                        'text': 'Retry Health Check',
                        'url': f'https://bidflow.example.com/api/rpa/retry/{tender_id}'
                    }]
                )
                raise ValueError("CA cert health check failed - USB key not detected")

            logger.info(f"[Guangdong] CA cert health check PASSED for tender {tender_id}")

            # Step 4: Navigate to login
            page.goto('https://gdgpo.czt.gd.gov.cn/login')

            # Step 5: Click CA cert login button (triggers native middleware)
            page.click('button:has-text("CA证书登录")')

            # Step 6: Alert operator to manually enter PIN on hardware device
            logger.info(f"[Guangdong] CA cert PIN prompt triggered for tender {tender_id}")
            send_dingtalk_alert(
                group='rpa_operators',
                tender_id=tender_id,
                platform='guangdong_zfcg',
                step='ca_cert_pin_entry',
                message=f"🔐 MANUAL PIN ENTRY REQUIRED: Guangdong ZFCG bid {tender_id}. Enter CA cert PIN on hardware device NOW. ⚠️ 1 attempt only - incorrect PIN = card lockout.",
                actions=[{
                    'text': 'Mark PIN Entered',
                    'url': f'https://bidflow.example.com/api/rpa/pin-entered/{tender_id}'
                }]
            )

            # Step 7: Poll for login success (max 5min)
            # Operator will click "Mark PIN Entered" button after entering PIN on device
            # RPA will then poll for success indicator on page
            pin_entered_signal = wait_for_operator_signal(tender_id, 'pin_entered', timeout=300)

            if not pin_entered_signal:
                logger.error(f"[Guangdong] Operator did not confirm PIN entry within 5min for tender {tender_id}")
                raise TimeoutError("Operator did not confirm CA cert PIN entry within 5min")

            # Wait for successful login (native middleware may take 10-30s)
            page.wait_for_selector('nav:has-text("我的项目")', timeout=60000)

            logger.info(f"[Guangdong] CA cert login SUCCESS for tender {tender_id}")

            # Step 8: Complete registration
            page.goto(f'https://gdgpo.czt.gd.gov.cn/projects/{tender.external_id}')
            page.click('button:has-text("报名")')

            # Wait for confirmation
            page.wait_for_selector('div:has-text("报名成功")', timeout=30000)

            # Save receipt
            screenshot_path = f'screenshots/guangdong/{tender_id}_registration_{datetime.now().strftime("%Y%m%d_%H%M%S")}.png'
            page.screenshot(path=screenshot_path)
            upload_to_minio(screenshot_path, f'rpa-receipts/{screenshot_path}')

            update_tender_state(tender_id, TenderState.REGISTERED)
            log_audit_event(tender_id, 'rpa_registration_success', {'platform': 'guangdong_zfcg', 'method': 'ca_cert_operator_assisted'})

            browser.close()

    except TimeoutError:
        logger.error(f"[Guangdong] Operator timeout for tender {tender_id}")
        # Do NOT auto-retry - move directly to DLQ
        raise
    except Exception as exc:
        logger.error(f"[Guangdong] Registration failed for tender {tender_id}: {exc}")
        # Max 1 retry, then DLQ (to avoid PIN lockout risk)
        if self.request.retries < 1:
            self.retry(exc=exc, countdown=600)  # 10-min delay
        else:
            raise
```

**Selectors**:
```yaml
guangdong_zfcg_selectors:
  health_check:
    url: "https://gdgpo.czt.gd.gov.cn/ca-check"
    success_indicator: "div:has-text('CA证书已就绪')"
    failure_indicator: "div:has-text('未检测到CA证书')"

  login:
    ca_cert_button: "button:has-text('CA证书登录')"
    # Note: PIN entry is handled by native Windows/macOS middleware, not web form
    success_indicator: "nav:has-text('我的项目')"

  registration:
    project_search: "input[placeholder='项目编号']"
    register_button: "button:has-text('报名')"
    confirmation: "div:has-text('报名成功')"
```

**Operator Standby Protocol**:

```yaml
standby_timeline:
  T-30min:
    action: Send DingTalk standby alert to operator
    message: "⚠️ STANDBY REQUIRED: Guangdong ZFCG bid {tender_id} submission starts in 30min"
    required_action: Operator acknowledges and prepares CA cert USB key

  T-15min:
    action: Reminder alert if not acknowledged
    message: "🔔 REMINDER: Guangdong ZFCG bid {tender_id} submission starts in 15min. Ensure CA cert ready."

  T-0min (submission start):
    action: Start RPA task
    health_check: Verify CA cert USB key detected
    operator_alert: "🔐 MANUAL PIN ENTRY REQUIRED NOW for bid {tender_id}"

  T+5min (timeout):
    action: Escalation alert if PIN not entered
    escalation_to: Manager + Admin
    next_steps: Manual submission fallback
```

**Health Check Pre-Validation**:

```python
# In tasks/validation.py

def validate_ca_cert_health(platform: str, enterprise_id: int) -> dict:
    """
    Pre-validation health check for CA certificate before submission.

    Checks:
    1. USB key detected by system
    2. CA cert middleware installed and running
    3. Certificate not expired
    4. Certificate issued by trusted authority

    Returns:
        {
            'status': 'healthy' | 'warning' | 'error',
            'checks': {
                'usb_detected': True/False,
                'middleware_running': True/False,
                'cert_valid': True/False,
                'cert_expiry': '2026-12-31'
            },
            'message': 'Health check details'
        }
    """
    from playwright.sync_api import sync_playwright

    # Launch browser with Playwright context manager (required for lifecycle management)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()

        try:
            # Navigate to platform-specific health check endpoint
            page.goto(f'https://gdgpo.czt.gd.gov.cn/ca-check')

            # Check USB key detection
            usb_detected = page.locator('div:has-text("CA证书已就绪")').is_visible(timeout=10000)

            if not usb_detected:
                return {
                    'status': 'error',
                    'checks': {'usb_detected': False},
                    'message': 'CA cert USB key not detected. Verify USB connection and drivers.'
                }

            # Check cert expiry
            cert_info = page.locator('#cert-info').inner_text()
            cert_expiry_match = re.search(r'有效期至：(\d{4}-\d{2}-\d{2})', cert_info)

            if cert_expiry_match:
                cert_expiry = datetime.strptime(cert_expiry_match.group(1), '%Y-%m-%d')
                days_until_expiry = (cert_expiry - datetime.utcnow()).days

                if days_until_expiry < 0:
                    return {
                        'status': 'error',
                        'checks': {'cert_valid': False, 'cert_expiry': cert_expiry.isoformat()},
                        'message': f'CA certificate EXPIRED on {cert_expiry.date()}'
                    }
                elif days_until_expiry < 30:
                    return {
                        'status': 'warning',
                        'checks': {'cert_valid': True, 'cert_expiry': cert_expiry.isoformat()},
                        'message': f'CA certificate expires in {days_until_expiry} days. Renew soon.'
                    }

            return {
                'status': 'healthy',
                'checks': {
                    'usb_detected': True,
                    'middleware_running': True,
                    'cert_valid': True,
                    'cert_expiry': cert_expiry.isoformat() if cert_expiry_match else 'unknown'
                },
                'message': 'CA certificate health check PASSED'
            }

        finally:
            browser.close()
```

**Fallback Strategy**:
- **Primary**: Operator-assisted CA cert with standby protocol
- **Fallback 1**: If health check fails → Alert operator to fix USB/driver issues (10min window)
- **Fallback 2**: If PIN entry fails → **DO NOT RETRY** (lockout risk) → Manual submission by operator
- **Fallback 3**: If submission window missed → Escalate to management for offline submission options

---

## 4. Credential Vault Integration

### 4.1 HashiCorp Vault Schema

**Purpose**: Store platform credentials securely with encryption at rest and access audit logging.

```yaml
# Vault path structure: secret/rpa/{platform}/{enterprise_id}

secret/rpa/shanghai_zfcg/enterprise_001:
  username: "operator_zhang"
  password: "encrypted_password_hash"
  storage_state: "base64_encoded_playwright_state"
  session_expiry: "2025-10-17T10:30:00Z"
  last_login_success: "2025-10-16T14:25:10Z"

secret/rpa/beijing_ggzy/enterprise_001:
  username: "operator_li"
  password: "encrypted_password_hash"
  storage_state: "base64_encoded_playwright_state"
  session_expiry: "2025-10-16T22:30:00Z"

secret/rpa/guangdong_zfcg/enterprise_001:
  username: "operator_wang"
  password: "encrypted_password_hash"
  ca_cert_info:
    cert_serial: "1234567890ABCDEF"
    cert_expiry: "2026-12-31"
    last_health_check: "2025-10-16T09:00:00Z"
    health_status: "healthy"
```

### 4.2 Session State Management

**Session Validity Periods**:
- **CCGP Central**: N/A (read-only, no session)
- **Shanghai ZFCG**: 24 hours
- **Beijing GGZY**: 12 hours
- **Guangdong ZFCG**: 8 hours (CA cert session)

**Session Refresh Strategy**:

```python
# In utils/vault.py

def get_or_refresh_session(platform: str, enterprise_id: int) -> dict:
    """
    Get stored session state or refresh if expired.

    Workflow:
    1. Fetch credentials from Vault
    2. Check session_expiry timestamp
    3. If expired: Trigger fresh login (with 2FA if needed) and update Vault
    4. If valid: Return stored storage_state
    """
    secret_path = f'secret/rpa/{platform}/{enterprise_id}'
    credentials = vault_client.read(secret_path)

    if not credentials:
        raise ValueError(f"No credentials found for {platform} enterprise {enterprise_id}")

    # Check session expiry
    session_expiry = datetime.fromisoformat(credentials.get('session_expiry', '1970-01-01T00:00:00Z'))

    if datetime.utcnow() >= session_expiry:
        logger.info(f"[Vault] Session expired for {platform} enterprise {enterprise_id}, triggering refresh")

        # Trigger fresh login (will handle 2FA if needed)
        new_storage_state = perform_fresh_login(platform, credentials)

        # Calculate new expiry based on platform
        expiry_hours = {
            'shanghai_zfcg': 24,
            'beijing_ggzy': 12,
            'guangdong_zfcg': 8
        }
        new_expiry = datetime.utcnow() + timedelta(hours=expiry_hours.get(platform, 12))

        # Update Vault
        vault_client.write(secret_path, {
            **credentials,
            'storage_state': new_storage_state,
            'session_expiry': new_expiry.isoformat(),
            'last_login_success': datetime.utcnow().isoformat()
        })

        return {**credentials, 'storage_state': new_storage_state}

    else:
        logger.info(f"[Vault] Session valid for {platform} enterprise {enterprise_id} until {session_expiry}")
        return credentials
```

---

## 5. Escalation & Fallback Matrix

### 5.1 Escalation Triggers

| Scenario | Condition | Escalation Level | Notification Channels | Action Required |
|----------|-----------|------------------|----------------------|-----------------|
| **Operator timeout (3min SLA)** | No operator response within 3min for SMS/captcha | Level 1 | DingTalk (reviewer + manager) | Reassign to backup operator |
| **CA cert health check failure** | USB key not detected or cert expired | Level 2 | DingTalk (operator + admin) | Fix hardware/driver issue within 10min |
| **CA cert PIN lockout** | Incorrect PIN attempt or card locked | Level 3 | DingTalk + SMS (admin + CEO) | Manual submission fallback required |
| **Max retries exhausted** | Task failed after all retries | Level 2 | DingTalk + Email (manager + admin) | Review logs and manual retry |
| **Submission window missed** | Current time > deadline - 30min | Level 3 | DingTalk + SMS + Phone (all stakeholders) | Emergency offline submission |

### 5.2 Fallback Decision Tree

```mermaid
graph TD
    A[RPA Task Starts] --> B{2FA Detected?}

    B -->|CCGP: Captcha| C[Exponential Backoff Retry]
    C --> D{Retry Success?}
    D -->|Yes| E[Complete Task]
    D -->|No after 3 retries| F[Skip Cycle, Wait for Next Cron]

    B -->|Shanghai/Beijing: SMS/Captcha| G[Stateful Pause + Operator Alert]
    G --> H{Operator Responds <3min?}
    H -->|Yes| E
    H -->|No| I[Reassign to Backup Operator]
    I --> J{Backup Responds <3min?}
    J -->|Yes| E
    J -->|No| K[Move to DLQ + Manager Escalation]

    B -->|Guangdong: CA Cert| L[Operator Standby Protocol]
    L --> M{Health Check Pass?}
    M -->|No| N[Alert Operator: Fix USB/Driver 10min]
    N --> O{Fixed?}
    O -->|Yes| P[Continue with CA Cert Login]
    O -->|No| Q[Escalate to Admin: Manual Submission]

    M -->|Yes| P
    P --> R{PIN Entry Success?}
    R -->|Yes| E
    R -->|No| Q

    K --> S[Manual Investigation + Retry]
    Q --> T[Manual Offline Submission]
```

---

## 6. Metrics & Monitoring

### 6.1 Success Rate Tracking

**Prometheus Metrics**:

```python
# Platform-specific RPA success rate
rpa_success_rate = Gauge('rpa_success_rate', 'RPA automation success rate', ['platform'])

# 2FA handling metrics
rpa_2fa_detected_total = Counter('rpa_2fa_detected_total', 'Total 2FA prompts detected', ['platform', '2fa_type'])
rpa_2fa_resolved_total = Counter('rpa_2fa_resolved_total', 'Total 2FA prompts resolved', ['platform', '2fa_type', 'resolution'])
rpa_operator_response_time = Histogram('rpa_operator_response_time_seconds', 'Operator response time for 2FA', ['platform'])

# Session reuse metrics
rpa_session_reuse_success = Counter('rpa_session_reuse_success_total', 'Successful session reuse', ['platform'])
rpa_session_refresh_required = Counter('rpa_session_refresh_required_total', 'Session refresh required', ['platform'])
```

**Grafana Dashboard Queries**:

1. **RPA Success Rate by Platform** (target: ≥80%):
   ```promql
   avg_over_time(rpa_success_rate{platform=~"shanghai_zfcg|beijing_ggzy|guangdong_zfcg"}[7d])
   ```

2. **2FA Resolution Rate** (SMS/captcha solved vs. timeout):
   ```promql
   sum(rpa_2fa_resolved_total{resolution="solved"}) / sum(rpa_2fa_detected_total) * 100
   ```

3. **Operator Response Time p95** (target: <180s):
   ```promql
   histogram_quantile(0.95, sum(rate(rpa_operator_response_time_bucket[5m])) by (le, platform))
   ```

4. **Session Reuse Effectiveness** (reduce 2FA frequency):
   ```promql
   sum(rpa_session_reuse_success_total) / (sum(rpa_session_reuse_success_total) + sum(rpa_session_refresh_required_total)) * 100
   ```

### 6.2 Alert Rules

```yaml
# Prometheus alert rules for RPA operations

groups:
  - name: rpa_alerts
    interval: 60s
    rules:
      - alert: RPASuccessRateLow
        expr: avg_over_time(rpa_success_rate[1h]) < 0.80
        for: 30m
        labels:
          severity: warning
        annotations:
          summary: "RPA success rate below 80% for {{ $labels.platform }}"
          description: "Success rate: {{ $value }}%. Investigate recent failures."

      - alert: OperatorResponseTimeSlow
        expr: histogram_quantile(0.95, sum(rate(rpa_operator_response_time_bucket[5m])) by (le, platform)) > 180
        for: 15m
        labels:
          severity: warning
        annotations:
          summary: "Operator response time p95 exceeds 3min SLA for {{ $labels.platform }}"
          description: "p95 response time: {{ $value }}s. Check operator availability."

      - alert: CAcertHealthCheckFailure
        expr: increase(rpa_ca_cert_health_check_failed_total{platform="guangdong_zfcg"}[1h]) > 0
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "Guangdong ZFCG CA cert health check failing"
          description: "Health check failed {{ $value }} times in last hour. Verify USB key and drivers."

      - alert: SessionRefreshRateHigh
        expr: sum(rate(rpa_session_refresh_required_total[1h])) by (platform) > 0.5
        for: 30m
        labels:
          severity: info
        annotations:
          summary: "High session refresh rate for {{ $labels.platform }}"
          description: "Session expiring frequently, consider increasing validity period if platform allows."
```

---

## 7. Acceptance Checklist

**Before MVP Launch (2025-10-31)**:

### 7.1 Platform-Specific Tests

- [ ] **CCGP Central**: Aggregation runs successfully every 30min, captcha fallback alert tested
- [ ] **Shanghai ZFCG**: SMS stateful pause tested with <3min operator response, session reuse validated (24h)
- [ ] **Beijing GGZY**: Dual 2FA (SMS + captcha) handled sequentially, session reuse validated (12h)
- [ ] **Guangdong ZFCG**: Operator standby protocol tested, CA cert health check validated, PIN entry confirmed (NO AUTO-RETRY)

### 7.2 Reliability Tests

- [ ] **Stateful Pause**: Redis state persists correctly with 3min TTL, operator can resume from exact point
- [ ] **Timeout Handling**: Escalation alerts triggered at T+3min for operator timeout
- [ ] **Session Reuse**: Playwright `storage_state` correctly saves/loads, reducing 2FA frequency by ≥50%
- [ ] **Retry Logic**: Exponential backoff tested, max retries enforced (Guangdong: 1 retry only)
- [ ] **DLQ Integration**: Failed tasks captured in dead letter queue with admin retry interface

### 7.3 Security & Compliance

- [ ] **Vault Integration**: Credentials stored encrypted, access audit logs captured
- [ ] **Audit Trail**: All 2FA events logged with actor, action, platform, timestamp
- [ ] **No Hardcoded Secrets**: Grep confirms no credentials in source code
- [ ] **Operator Access Control**: Only authorized RPAOps role can access resume API endpoints

### 7.4 Monitoring & Observability

- [ ] **Prometheus Metrics**: All RPA metrics instrumented (success rate, 2FA detection, operator response time)
- [ ] **Grafana Dashboard**: Platform success rates, 2FA resolution rates, session reuse effectiveness displayed
- [ ] **Alert Rules**: Configured for low success rate, slow operator response, CA cert health failures
- [ ] **DingTalk Notifications**: All operator alerts include tender ID, platform, step, action buttons

---

**Status**: Design complete, implementation ready for integration testing before 2025-10-31 deadline.
