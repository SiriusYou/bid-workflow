# Quickstart: Opportunity Aggregation & Subscription System

**Feature**: 001-opportunity-aggregation-subscription
**Audience**: Developers implementing this feature
**Estimated Setup Time**: 30 minutes

## Prerequisites

**Required**:

- Python 3.10+ installed
- PostgreSQL 14+ running locally or accessible via connection string
- Redis 7+ running locally (default: localhost:6379)
- Node.js 18+ and npm/yarn for frontend development

**Recommended**:

- Docker Desktop (for containerized PostgreSQL/Redis)
- Postman or similar API testing tool
- VS Code with Python and TypeScript extensions

## Setup Steps

### 1. Database Setup

**Apply schema migrations**:

```bash
# Navigate to project root
cd /Users/youjia/dev/bid-workflow

# Apply opportunity aggregation schema (from schema.sql lines 59-201)
psql -U <username> -d bid_workflow < docs/03-architecture/data-model/schema.sql

# Verify tables created
psql -U <username> -d bid_workflow -c "\dt opportunity platform_poll_state rpa_intervention_queue"
```

**Expected output**:

```text
 Schema |          Name              | Type  | Owner
--------+----------------------------+-------+-------
 public | opportunity                | table | user
 public | platform_poll_state        | table | user
 public | rpa_intervention_queue     | table | user
```

**Bootstrap platform poll state**:

The schema automatically initializes the 4 platforms (lines 194-200), but verify:

```sql
SELECT platform, last_poll_status, last_new_opportunity_timestamp
FROM platform_poll_state
ORDER BY platform;
```

Expected: 4 rows with `last_poll_status = 'success'` and `last_new_opportunity_timestamp = NULL` (triggers initial full scan).

---

### 2. Backend Development Environment

**Create virtual environment**:

```bash
cd backend
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

**Install dependencies**:

```bash
pip install fastapi[all] sqlalchemy[asyncio] asyncpg apscheduler celery[redis] redis playwright pydantic-settings python-jose[cryptography] passlib
```

**Create `.env` file**:

```env
# Database
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/bid_workflow

# Redis
REDIS_URL=redis://localhost:6379/0

# Celery Broker
CELERY_BROKER_URL=redis://localhost:6379/1
CELERY_RESULT_BACKEND=redis://localhost:6379/2

# JWT Authentication
SECRET_KEY=<generate-with: openssl rand -hex 32>
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30

# Platform Credentials (placeholder - replace with real credentials)
CCGP_USERNAME=your_username
CCGP_PASSWORD=your_password
SHANGHAI_USERNAME=your_username
SHANGHAI_PASSWORD=your_password
# ... (repeat for all 4 platforms)

# Notification Settings
DINGTALK_WEBHOOK_URL=https://oapi.dingtalk.com/robot/send?access_token=xxx
EMAIL_SMTP_HOST=smtp.aliyun.com
EMAIL_SMTP_PORT=465
EMAIL_FROM=noreply@example.com
EMAIL_PASSWORD=your_smtp_password

# Calendar API Integration (T062-PROD: FR-032)
# When disabled (default), calendar notifications fall back to email with .ics attachment
CALENDAR_API_ENABLED=false
CALENDAR_PLATFORM=dingtalk  # or "wechat_work"

# DingTalk Calendar API (get from https://open.dingtalk.com)
DINGTALK_APP_KEY=
DINGTALK_APP_SECRET=

# WeChat Work Calendar API (get from https://work.weixin.qq.com)
WECHAT_CORP_ID=
WECHAT_CORP_SECRET=
WECHAT_AGENT_ID=

# Feature Flags
ENABLE_ML_RECOMMENDATIONS=false  # Set true when ML model ready
```

---

### 3. Run Aggregation Scheduler (Local Testing)

**Start APScheduler cron**:

```bash
cd backend/src
python -m services.aggregation.scheduler
```

**Expected output**:

```text
[2025-10-18 10:00:00] INFO: APScheduler started
[2025-10-18 10:00:00] INFO: Scheduled job 'aggregate_all_platforms' (trigger: cron[minute='*/30'])
[2025-10-18 10:00:00] INFO: Executing aggregate_all_platforms
[2025-10-18 10:00:15] INFO: ccgp_central: Full scan mode (last_new_opportunity_timestamp=NULL)
[2025-10-18 10:00:45] INFO: ccgp_central: Discovered 127 opportunities
[2025-10-18 10:00:45] INFO: ccgp_central: Health status = healthy (response_time=1.2s, success_rate=98%)
```

**Verify database**:

```sql
SELECT COUNT(*) FROM opportunity WHERE source_platform = 'ccgp_central';
-- Expected: 127 (or whatever was discovered)

SELECT platform, last_new_opportunity_timestamp, health_status
FROM platform_poll_state
WHERE platform = 'ccgp_central';
-- Expected: last_new_opportunity_timestamp populated, health_status = 'healthy'
```

---

### 4. Run Celery Workers (Background Jobs)

**Start Celery worker** (separate terminal):

```bash
cd backend
source venv/bin/activate
celery -A tasks.celery_app worker --loglevel=info
```

**Expected output**:

```text
[tasks]
  . tasks.aggregation.aggregate_platform
  . tasks.matching.match_subscriptions
  . tasks.notification.send_notifications
```

**Test subscription matching manually**:

```python
# In Python shell
from tasks.matching import match_subscriptions
result = match_subscriptions.delay()
result.get(timeout=10)  # Wait for completion
```

---

### 5. API Server Setup

**Run FastAPI development server**:

```bash
cd backend
source venv/bin/activate
uvicorn src.api.main:app --reload --port 8000
```

**Access API docs**: <http://localhost:8000/docs>

**Test endpoints** (using Postman or curl):

```bash
# 1. List opportunities (requires authentication)
curl -X GET "http://localhost:8000/v1/opportunities?keyword=软件开发&limit=10" \
  -H "Authorization: Bearer <your_jwt_token>"

# 2. Create subscription
curl -X POST "http://localhost:8000/v1/subscriptions" \
  -H "Authorization: Bearer <your_jwt_token>" \
  -H "Content-Type: application/json" \
  -d '{
    "keywords": ["软件开发", "系统集成"],
    "regions": ["上海市"],
    "notification_channels": {
      "dingtalk": true,
      "email": true,
      "calendar": false
    },
    "notification_frequency": "realtime"
  }'

# 3. Get platform health
curl -X GET "http://localhost:8000/v1/platforms" \
  -H "Authorization: Bearer <your_jwt_token>"
```

---

### 6. Frontend Development Setup

**Install dependencies**:

```bash
cd frontend
npm install
# or
yarn install
```

**Start development server**:

```bash
npm run dev
# or
yarn dev
```

**Access dashboard**: <http://localhost:3000>

**Key pages**:

- `/opportunities` - Opportunity dashboard with keyword/region filters
- `/subscriptions` - Subscription management interface
- `/platforms` - Platform health monitoring dashboard

---

## Testing Strategy

### Contract Tests (Platform APIs)

Test that platform adapters correctly parse HTML and extract opportunities:

```bash
cd backend
pytest tests/contract/test_ccgp_api.py -v
```

**Example test**:

```python
# tests/contract/test_ccgp_api.py
def test_ccgp_opportunity_extraction():
    """Verify CCGP adapter extracts required fields from real HTML"""
    adapter = CCGPAdapter()
    html_sample = load_fixture('ccgp_sample.html')
    opportunities = adapter.extract_opportunities(html_sample)

    assert len(opportunities) > 0
    assert all(opp.tender_title for opp in opportunities)
    assert all(opp.publication_date for opp in opportunities)
    assert all(opp.opportunity_url for opp in opportunities)
```

### Integration Tests (Aggregation Workflow)

Test end-to-end aggregation → matching → notification flow:

```bash
pytest tests/integration/test_aggregation_flow.py -v
```

**Example test**:

```python
# tests/integration/test_aggregation_flow.py
def test_full_aggregation_workflow(db_session):
    """Test: poll platform → match subscriptions → send notifications"""
    # 1. Create subscription
    subscription = create_test_subscription(keywords=["软件开发"])

    # 2. Run aggregation
    result = aggregate_platform('ccgp_central')
    assert result['opportunities_discovered'] > 0

    # 3. Verify matches
    matches = db_session.query(SubscriptionMatch).filter_by(
        subscription_id=subscription.id
    ).all()
    assert len(matches) > 0

    # 4. Verify notifications sent
    assert matches[0].notification_status == 'sent'
```

### Unit Tests (Business Logic)

Test priority scoring formula (FR-030):

```bash
pytest tests/unit/test_priority_scoring.py -v
```

**Example test**:

```python
# tests/unit/test_priority_scoring.py
def test_priority_score_timeout_urgency():
    """FR-030: Verify exponential urgency as timeout approaches"""
    import math
    from datetime import datetime, timedelta

    paused_at = datetime.now() - timedelta(seconds=120)  # 120s elapsed
    timeout_at = paused_at + timedelta(seconds=180)

    score = calculate_priority_score(
        paused_at=paused_at,
        timeout_at=timeout_at,
        submission_deadline=None,
        platform_failures_24h=0,
        platform_polls_24h=48
    )

    expected_timeout_component = (1 - math.exp(-120 / 60)) * 0.4  # ~0.346
    assert abs(score - expected_timeout_component) < 0.01  # Within tolerance
```

### E2E Tests (Playwright)

Test user journey: create subscription → receive notification:

```bash
playwright test tests/e2e/test_subscription_flow.spec.ts
```

**Example test**:

```typescript
// tests/e2e/test_subscription_flow.spec.ts
test('user creates subscription and receives notification', async ({ page }) => {
  // 1. Login as BidManager
  await page.goto('http://localhost:3000/login');
  await page.fill('[name=username]', 'bidmanager@example.com');
  await page.fill('[name=password]', 'password');
  await page.click('button[type=submit]');

  // 2. Navigate to subscriptions page
  await page.goto('http://localhost:3000/subscriptions');

  // 3. Create subscription
  await page.click('button:has-text("Create Subscription")');
  await page.fill('[name=keywords]', '软件开发,系统集成');
  await page.fill('[name=regions]', '上海市');
  await page.check('[name=dingtalk]');
  await page.click('button:has-text("Save")');

  // 4. Wait for notification (mock aggregation trigger)
  await expect(page.locator('.notification-toast')).toContainText('New opportunities matched');
});
```

---

## Troubleshooting

### Issue: "Full scan every poll despite opportunities discovered"

**Symptom**: `last_new_opportunity_timestamp` remains NULL after successful polls

**Diagnosis**:

```sql
SELECT platform, last_new_opportunity_timestamp, last_poll_status
FROM platform_poll_state;
```

**Fix**: Verify aggregation service updates `last_new_opportunity_timestamp` after each successful poll:

```python
# In services/aggregation/scheduler.py
max_publication_date = db.query(func.max(Opportunity.publication_date)).scalar()
poll_state.last_new_opportunity_timestamp = max_publication_date
db.commit()
```

---

### Issue: "3 consecutive failures not triggering full scan reset"

**Symptom**: Platform stays in degraded state without auto-recovery

**Diagnosis**:

```sql
SELECT platform, failure_count_24h, last_new_opportunity_timestamp
FROM platform_poll_state
WHERE failure_count_24h >= 3;
```

**Fix**: Verify automatic reset logic (FR-037) in aggregation service:

```python
if poll_state.failure_count_24h >= 3:
    logger.warning(f"{platform}: 3 consecutive failures, resetting to full scan")
    poll_state.last_new_opportunity_timestamp = None
    poll_state.failure_count_24h = 0
    db.commit()
```

---

### Issue: "Calendar notifications not falling back to email"

**Symptom**: Notification status stuck in 'pending' when calendar API fails

**Diagnosis**: Check notification logs for calendar API errors without email fallback

**Fix**: Verify immediate fallback logic (FR-032):

```python
try:
    calendar_api.send_invite(event_data)
    notification.notification_status = 'sent'
except CalendarAPIError as e:
    logger.warning(f"Calendar API failed: {e}, falling back to email")
    audit_log.record(event="calendar_fallback", reason=str(e))
    email_service.send_with_ics_attachment(event_data)
    notification.notification_status = 'sent'  # Mark sent via fallback
```

---

### Issue: "Subscription match rate always NULL"

**Symptom**: `match_rate` field in analytics endpoint returns NULL even with matches

**Diagnosis**:

```sql
-- Check if opportunities_in_window < 10 (threshold per FR-033)
SELECT
  COUNT(*) as opportunities_7d,
  (SELECT COUNT(*) FROM subscription_match WHERE subscription_id = '<uuid>' AND matched_at > now() - interval '7 days') as matches_7d
FROM opportunity
WHERE publication_date > now() - interval '7 days';
```

**Fix**: Match rate requires minimum 10 opportunities in window:

```python
if opportunities_in_window < 10:
    return {"match_rate": None, "reason": "Insufficient sample size (<10 opportunities)"}

match_rate = (matches_in_window / opportunities_in_window) * 100
return {"match_rate": round(match_rate, 2)}
```

---

## Next Steps

1. **Platform Credentials**: Replace placeholder credentials in `.env` with real platform accounts
2. **Notification Integration**: Configure DingTalk webhook and email SMTP settings
3. **Calendar API** (Optional): Set `CALENDAR_API_ENABLED=true` and configure DingTalk/WeChat Work
   credentials to enable native calendar invites (falls back to email with .ics per FR-032)
4. **ML Model**: Train and deploy recommendation model for `match_score` scoring (FR-035)
5. **Monitoring**: Set up Prometheus + Grafana dashboards for platform health metrics (FR-036)
6. **RPA Intervention UI**: Build operator dashboard for intervention queue (FR-030)

## Additional Resources

- **API Documentation**: <http://localhost:8000/docs> (Swagger UI)
- **Database Schema**: `docs/03-architecture/data-model/schema.sql`
- **Platform Integration Guide**: `docs/03-architecture/integration/platforms.md`
- **RPA Compliance Policy**: `docs/04-security-compliance/scraping_policy.md`
- **Feature Specification**: `specs/001-opportunity-aggregation-subscription/spec.md`
