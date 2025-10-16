# Notification Delivery Mechanism - Architecture Decision

**Date**: 2025-10-09
**Status**: Recommended
**Context**: 投标全流程管理系统 (Bid Workflow Management System) MVP

---

## Executive Summary

### Decision

**Multi-Channel Hybrid Approach**:

1. **Primary Channel (Real-time & Actionable)**: **DingTalk (钉钉) or WeChat Work (企业微信)**
   - Choice driven by client's existing collaboration platform
   - Default recommendation: **DingTalk** (superior API documentation, developer experience)

2. **Secondary Channel (Digests & Formal Records)**: **Alibaba Cloud DirectMail (阿里云邮件推送)**
   - Most reliable email delivery in China
   - Compliance-ready, cost-effective

3. **Calendar Integration**: **Native IM Platform Calendars (DingTalk/WeChat Work Calendar APIs)**
   - Programmatic event creation with reminders
   - Superior to `.ics` file exports for user experience

### Rationale

- **Chinese Business Reality**: DingTalk/WeChat Work have >80% enterprise adoption in China vs. <5% for Slack/Teams
- **Compliance**: Alibaba Cloud DirectMail ensures data sovereignty, ICP compliance, and reliable deliverability within China
- **Audit Requirements**: Both platforms provide delivery confirmation webhooks for audit trail compliance
- **User Experience**: Calendar API integration creates persistent reminders in users' daily workflow tools
- **Cost Efficiency**: ~¥0-15/month for email, IM notifications effectively free with corporate subscription

---

## Requirements Analysis

### Notification Requirements

| Requirement | Target SLA | Critical Success Factor |
|-------------|------------|------------------------|
| **Real-time alerts** (Opportunity matches) | Within 4 hours | Immediate visibility, actionable |
| **Daily digest emails** (Aggregated opportunities) | 8:00 AM daily | Reliable delivery, spam-free |
| **Deadline reminders** (T-2d, T-1d, T-4h) | On-time delivery | Persistent, user-managed |
| **Review assignment notifications** | Immediate | Delivery confirmation for audit |
| **Escalations** (Blocking issues) | <30 min | Multi-channel redundancy |

### Workflow SLA Context (from `docs/02-process/sla_raci.md`)

- **Screening (筛查)**: 24h SLA
- **Registration (报名购标)**: 24h SLA
- **Preparation (准备与清单)**: 48h SLA
- **Decision (成本会决策)**: 24h SLA
- **Review (审核)**: 48h SLA, blocking issues escalate
- **Submission (提交)**: T-1d before deadline

**Critical Constraint**: Missed notifications can cascade into SLA breaches and missed bid deadlines (non-recoverable).

---

## Detailed Evaluation

### 1. Email Services Comparison

| Feature | Alibaba Cloud DirectMail | AWS SES (China) | SendGrid | Self-Hosted (Postfix) |
|---------|-------------------------|-----------------|----------|----------------------|
| **Deliverability in China** | ⭐⭐⭐⭐⭐ Excellent | ⭐⭐⭐⭐ Very Good | ⭐⭐ Moderate (GFW delays) | ⭐⭐ Poor (IP reputation risk) |
| **Delivery Confirmation** | ✅ Webhooks (delivery, bounce, open, click) | ✅ SNS topics (delivery, bounce, complaint) | ✅ Comprehensive webhooks | ❌ Manual (parse SMTP logs) |
| **China Compliance** | ✅ Native, ICP-ready, data sovereignty | ✅ Requires China AWS account + ICP | ❌ Data processed outside China | ⚠️ Self-managed compliance |
| **Integration Complexity** | ⭐⭐⭐ REST API, SDKs (Python, Java, etc.) | ⭐⭐⭐⭐ Mature Boto3 SDK | ⭐⭐⭐⭐ Excellent APIs | ❌ Direct SMTP (complex maintenance) |
| **Rate Limits** | High, scalable (default generous) | High, scalable (support request) | Tiered by plan | Hardware/IP reputation limited |
| **Cost (15k emails/mo)** | ~¥0-15 CNY (free tier: 2,000/day) | ~$2-3 USD | $0-19.95 USD (free: 100/day) | Infrastructure costs |

**Winner**: **Alibaba Cloud DirectMail**

**Rationale**:
- Native China optimization (best deliverability)
- Full compliance (ICP, data sovereignty)
- Cost-effective (likely free tier coverage for MVP)
- Proven scale (Tmall Double 11 email infrastructure)

**AWS SES China Alternative**: Valid if already using AWS China infrastructure, but requires separate account setup and ICP filing.

---

### 2. IM Platform Comparison

| Feature | DingTalk (钉钉) | WeChat Work (企业微信) | Feishu/Lark (飞书) | Slack/Teams |
|---------|----------------|---------------------|-------------------|------------|
| **User Adoption (China)** | ⭐⭐⭐⭐⭐ Dominant in enterprise | ⭐⭐⭐⭐⭐ Ubiquitous (personal + business) | ⭐⭐⭐ Growing (tech companies) | ⭐ Minimal (<5% adoption) |
| **Delivery Confirmation** | ✅ Message read status API + callbacks | ✅ Message read status callbacks (task cards) | ✅ Read event callbacks | ✅ API available (not relevant) |
| **Calendar API** | ✅ Full event creation + reminders | ✅ Full event creation + reminders | ✅ Full event API | ✅ Outlook/Google integration |
| **Rate Limits (Group)** | ~20 msg/min/group (bots), higher for internal apps | ~20 msg/min/group (bots), higher for internal apps | Generous, documented limits | Varies by tier |
| **API/SDK Quality** | ⭐⭐⭐⭐ Well-documented, official SDKs (Java/Python/PHP/.NET) | ⭐⭐⭐ API powerful but bureaucratic, community SDKs better | ⭐⭐⭐⭐⭐ Modern, excellent docs | ⭐⭐⭐⭐⭐ Mature (not relevant) |
| **Integration Complexity** | ⭐⭐⭐ Medium (corporate app setup, user mapping) | ⭐⭐⭐ Medium (corporate app setup, token management) | ⭐⭐⭐ Medium-Low (better developer UX) | N/A (blocked/slow in China) |
| **Enterprise Workflow Features** | ⭐⭐⭐⭐⭐ Native approval flows, OA integration | ⭐⭐⭐⭐ Strong business ecosystem | ⭐⭐⭐⭐ Modern collaboration tools | Limited in China |
| **Cost** | Effectively free (corporate subscription) | Effectively free (corporate subscription) | Free tier + paid plans | Not recommended |

**Winner**: **DingTalk (钉钉)** (with WeChat Work as viable alternative)

**Rationale**:
- **DingTalk Advantages**:
  - Superior API documentation and developer experience
  - Native enterprise workflow features (approval flows align with bid review process)
  - Stronger OA (Office Automation) ecosystem in China
  - Better rate limit transparency

- **WeChat Work Advantages**:
  - Higher personal usage (users already active daily)
  - Broader ecosystem (payments, mini-programs)
  - Better for client-facing scenarios

**Recommendation Logic**:
1. **If client already uses DingTalk/WeChat Work**: Use existing platform (no new adoption cost)
2. **Greenfield deployment**: Default to **DingTalk** for superior developer experience
3. **Hybrid organizations**: Support both (abstraction layer in notification service)

**Feishu/Lark**: Excellent product but smaller user base; consider if client is tech-forward startup.

---

### 3. Calendar Integration Comparison

| Approach | Pros | Cons | Recommendation |
|----------|------|------|----------------|
| **iCal File Export (`.ics`)** | ✅ Universal compatibility<br>✅ No platform lock-in | ❌ Manual import required<br>❌ No automatic updates<br>❌ Poor UX (extra steps) | ❌ Avoid |
| **CalDAV Server** | ✅ Standard protocol<br>✅ Automatic sync | ❌ Complex infrastructure<br>❌ User auth/setup overhead<br>❌ Not native to IM platforms | ❌ Avoid for MVP |
| **Native IM Calendar APIs** (DingTalk/WeChat Work) | ✅ **Zero user friction** (automatic)<br>✅ Persistent reminders<br>✅ Platform-native UX<br>✅ Programmatic control | ⚠️ Platform lock-in (mitigated by abstraction) | ✅ **Recommended** |

**Winner**: **Native IM Calendar APIs (DingTalk/WeChat Work)**

**Rationale**:
- **Zero Friction**: Events appear automatically in users' daily calendar without manual steps
- **Persistent Reminders**: Platform sends push notifications at T-2d, T-1d, T-4h
- **User Behavior**: Users already live in DingTalk/WeChat Work calendars for daily work
- **SLA Alignment**: Critical for time-sensitive bid workflows where missed reminders = missed deadlines

**Implementation**: Use abstraction layer (see Architecture section) to support multiple calendar backends if needed.

---

## Cost Analysis (MVP Scale)

**Assumptions**:
- 500 notifications/day, 15,000/month
- 20 active users (Bid Managers + Reviewers)
- 50 concurrent tender projects

| Service | Monthly Cost | Notes |
|---------|--------------|-------|
| **Alibaba Cloud DirectMail** | ~¥0-15 CNY (~$0-2 USD) | Free tier: 2,000 emails/day. After: ¥2.4 per 1,000 emails. MVP likely fully covered by free tier. |
| **AWS SES (China)** | ~$2-3 USD | ~$0.13 per 1,000 emails (China region pricing) |
| **DingTalk/WeChat Work API** | ¥0 (included) | IM notifications included in standard corporate subscription (~¥200-500/user/year for platform, not per-message). |

**Total Estimated Monthly Cost**: **~¥0-20 CNY (~$0-3 USD)**

**Conclusion**: Cost is negligible. Decision should prioritize reliability, compliance, and user experience.

---

## Integration Complexity Assessment

### 1. Alibaba Cloud DirectMail (Low-Medium)

**One-Time Setup (1-2 days)**:
- Domain verification (DNS records)
- SPF/DKIM configuration
- Sender address approval
- API credentials (AccessKey/SecretKey)

**Ongoing Complexity**:
- ⭐⭐ Low: Standard REST API, straightforward SDK usage
- Webhook handling for delivery confirmations (straightforward)

**Gotchas**:
- Chinese documentation sometimes more up-to-date than English
- Initial email warming period (not an issue at MVP scale)

---

### 2. DingTalk / WeChat Work (Medium)

**One-Time Setup (2-3 days)**:
- Corporate account administrator creates "Internal Enterprise Application" (内部企业应用)
- Grant permissions:
  - `message.send` (send messages)
  - `user.read` (read user directory)
  - `calendar.write` (create events)
- Obtain credentials: `CorpID`, `AppKey`, `AppSecret`
- Configure webhook callback URL (for delivery confirmations)

**Ongoing Complexity**:
- ⭐⭐⭐ Medium: Token management (`access_token` expires every 2 hours)
- User mapping: Map system `user_id` to IM platform `userid` (email/mobile match)
- Message format handling (text, markdown, interactive cards)

**Critical Implementation Details**:

1. **Access Token Management**:
   ```python
   # Anti-pattern: Fetch token on every API call (rate limit risk)
   # Correct pattern: Cache token for 7200s, refresh proactively
   class TokenManager:
       def get_token(self):
           if self.token_expired():
               self.refresh_token()
           return self.cached_token
   ```

2. **User Mapping Strategy**:
   ```python
   # One-time sync: Map system users to IM platform users
   # Key: Corporate email or mobile number
   # Store mapping in database for performance
   ```

3. **Rich Message Cards** (highly recommended):
   ```python
   # Plain text: Low engagement
   # Interactive card: Actionable buttons ("View Bid", "Accept Review")
   # Provides delivery confirmation via button click callbacks
   ```

**Gotchas**:
- **Authentication complexity**: OAuth2-like flow, token refresh logic required
- **User mapping**: Requires admin-level API access to list all users initially
- **Rate limits**: 20 msg/min/group for bots, higher for internal apps (use queue to smooth bursts)

---

## Recommended Architecture

### System Design: Notification Service (通知中心)

```
┌─────────────────────────────────────────────────────────────┐
│                    Business Logic Layer                      │
│  (Bid Workflow, Review Assignment, Deadline Tracking)        │
└────────────────────────┬────────────────────────────────────┘
                         │ Event: {"type": "review_assigned",
                         │         "user_id": 123, "tender_id": 456}
                         ▼
┌─────────────────────────────────────────────────────────────┐
│              Notification Service (Abstraction)              │
│  - send(user, message, channel, priority)                   │
│  - send_digest(users, opportunities, schedule="08:00")      │
│  - create_reminder(user, event, times=[T-2d, T-1d, T-4h])   │
└────────┬──────────────────────┬──────────────────────┬──────┘
         │                      │                      │
         ▼                      ▼                      ▼
┌────────────────┐    ┌────────────────┐    ┌────────────────┐
│  Email Channel │    │   IM Channel   │    │ Calendar Channel│
│   (DirectMail) │    │ (DingTalk/WxW) │    │ (DT/WxW Cal API)│
└────────┬───────┘    └────────┬───────┘    └────────┬───────┘
         │                     │                      │
         ▼                     ▼                      ▼
┌────────────────┐    ┌────────────────┐    ┌────────────────┐
│ Message Queue  │    │ Message Queue  │    │ Message Queue  │
│  (Email Jobs)  │    │   (IM Jobs)    │    │ (Calendar Jobs)│
└────────┬───────┘    └────────┬───────┘    └────────┬───────┘
         │                     │                      │
         ▼                     ▼                      ▼
┌────────────────┐    ┌────────────────┐    ┌────────────────┐
│ Worker: Send   │    │ Worker: Send   │    │ Worker: Create │
│ via DirectMail │    │ via DingTalk   │    │ Calendar Event │
│ API + Webhooks │    │ API + Webhooks │    │ via DT/WxW API │
└────────┬───────┘    └────────┬───────┘    └────────────────┘
         │                     │
         ▼                     ▼
┌─────────────────────────────────────────────────────────────┐
│                     Audit Log (audit_log table)              │
│  - notification_id, user_id, type, channel, status, timestamp│
│  - States: queued → sending → delivered → read (if available)│
└─────────────────────────────────────────────────────────────┘
```

### Key Architecture Principles

1. **Abstraction Layer**:
   - Business logic never calls provider APIs directly
   - Easy to add new channels (SMS, WeChat Official Account) or switch providers
   - Handles channel selection logic (e.g., escalation: IM → Email → SMS)

2. **Asynchronous Processing**:
   - All notifications go through message queue (RabbitMQ, Redis Streams, Celery)
   - **Handles bursts**: 100 opportunity matches trigger 100 notifications without blocking
   - **Retry logic**: Automatic retry on transient failures (network issues, API rate limits)
   - **Performance**: Business logic responds immediately, notifications sent in background

3. **Delivery Confirmation Pipeline**:
   ```
   [Notification Created] → [Queued] → [Sent to Provider API]
   → [Provider Acknowledged] → [Delivered (Webhook)] → [Read (Webhook)]
   ```
   - Each state logged to `audit_log` table with timestamp
   - Meets compliance requirement for delivery verification

4. **User Preference Management** (Future):
   - Users can configure: "Send urgent alerts to DingTalk, digests to Email"
   - Default: All critical notifications to IM + Email (redundancy)

---

## Implementation Roadmap

### Phase 1: Email Foundation (Week 1-2)

**Goal**: Reliable digest emails + audit trail

- [ ] Provision Alibaba Cloud DirectMail account, verify domain
- [ ] Implement `EmailChannel` class with DirectMail SDK
- [ ] Configure webhook endpoint for delivery confirmations
- [ ] Daily digest job (8:00 AM): Aggregate overnight opportunities
- [ ] Audit logging: `queued`, `sent`, `delivered`, `bounced`

**Test Cases**:
- Send test email, verify delivery confirmation webhook received
- Simulate bounce (invalid email), verify audit log captures failure
- Test daily digest with 10 opportunities, verify HTML rendering

---

### Phase 2: IM Integration (Week 3-4)

**Goal**: Real-time alerts + interactive notifications

- [ ] Create DingTalk/WeChat Work internal enterprise application
- [ ] Implement `access_token` management service (cache + refresh)
- [ ] User mapping: Sync system users ↔ IM platform users (via email/mobile)
- [ ] Implement `IMChannel` class:
  - Text messages for simple alerts
  - Interactive cards for review assignments (buttons: "Accept", "View Details")
- [ ] Configure webhook for message read status
- [ ] Opportunity match alerts: Send within 4h of discovery

**Test Cases**:
- Send message to test user, verify delivery + read status callback
- Interactive card: Click "Accept Review", verify callback triggers system action
- Burst test: Queue 50 notifications, verify rate-limit handling

---

### Phase 3: Calendar Reminders (Week 5)

**Goal**: Persistent deadline reminders

- [ ] Implement `CalendarChannel` class with DingTalk/WeChat Work calendar API
- [ ] Deadline tracking service: Calculate T-2d, T-1d, T-4h timestamps
- [ ] Create calendar events with reminders for:
  - Bid registration deadlines
  - Document submission deadlines (T-3d for initial draft)
  - Bid opening times
- [ ] Event updates: Modify reminders if deadline changes

**Test Cases**:
- Create test tender with deadline in 3 days, verify 3 calendar events created
- Update deadline, verify calendar events updated
- User receives platform-native push notification at T-4h

---

### Phase 4: Escalation & Multi-Channel (Week 6)

**Goal**: SLA breach prevention

- [ ] Escalation rules engine:
  - Review not accepted within 2h → Escalate to manager (IM + Email)
  - T-4h before deadline, document incomplete → Escalate to management
- [ ] Multi-channel redundancy:
  - Critical alerts: Send to both IM and Email simultaneously
- [ ] Do-not-disturb hours: Queue non-urgent notifications during 22:00-08:00

**Test Cases**:
- Simulate unacknowledged review for 2h, verify escalation triggered
- Simulate T-4h scenario with incomplete document, verify multi-channel alert

---

## Risk Mitigation

| Risk | Impact | Mitigation |
|------|--------|-----------|
| **IM Platform Downtime** | High (missed critical alerts) | - Email fallback channel<br>- Multi-channel redundancy for critical notifications<br>- Monitor platform status pages |
| **API Rate Limits Exceeded** | Medium (delayed notifications) | - Message queue smooths bursts<br>- Internal app permissions (higher limits)<br>- Exponential backoff retry |
| **User Mapping Failures** | Medium (notifications not delivered) | - Fallback to email if IM user not found<br>- Admin dashboard to review unmapped users<br>- Periodic sync job |
| **Email Deliverability Issues** | Medium (spam folder) | - Proper SPF/DKIM/DMARC setup<br>- Monitor bounce/complaint rates via webhooks<br>- Gradual email warming (not an issue at MVP scale) |
| **Webhook Endpoint Failures** | Low (missed delivery confirmations) | - Idempotent webhook processing<br>- Dead letter queue for failed deliveries<br>- Provider retry mechanisms |
| **Compliance/Data Sovereignty** | High (legal risk) | - Alibaba Cloud DirectMail (China-native)<br>- DingTalk/WeChat Work (China-based)<br>- Audit all data flows for cross-border transfer |

---

## Alternatives Considered

### 1. SendGrid (Email)

**Why Rejected**:
- **Deliverability**: Prone to GFW-related delays and inconsistent delivery in China
- **Compliance**: Data processed outside China (potential data sovereignty issues)
- **Cost**: Not meaningfully cheaper than Alibaba Cloud DirectMail

**When to Reconsider**: International expansion with non-China users.

---

### 2. Self-Hosted Email (Postfix/SMTP)

**Why Rejected**:
- **Complexity**: Extreme effort to maintain IP reputation and avoid blacklists
- **Reliability**: No delivery confirmation infrastructure out-of-the-box
- **Expertise**: Requires dedicated email operations expertise

**When to Reconsider**: Never. Email infrastructure is a commodity service.

---

### 3. Slack / Microsoft Teams (IM)

**Why Rejected**:
- **Adoption**: <5% enterprise adoption in China
- **Performance**: Often blocked or slow due to GFW
- **User Behavior**: Users don't actively monitor these platforms in China

**When to Reconsider**: International teams or joint ventures with Western partners (hybrid deployment).

---

### 4. iCal File Export (Calendar)

**Why Rejected**:
- **User Friction**: Requires manual import, no automatic updates
- **SLA Risk**: Users may forget to import, missing critical deadlines
- **Maintenance**: Updates require re-export and re-import

**When to Reconsider**: As a supplementary option for users who refuse IM platform adoption (edge case).

---

## Success Metrics (3-Month Post-Launch)

| Metric | Target | Measurement |
|--------|--------|-------------|
| **Email Delivery Rate** | ≥98% | DirectMail webhook confirmations / total sent |
| **IM Delivery Rate** | ≥99% | DingTalk/WeChat Work webhook confirmations / total sent |
| **Notification Latency (Real-time)** | ≤5 minutes (p95) | Time from event trigger to delivery confirmation |
| **Calendar Reminder Effectiveness** | ≥95% users acknowledge T-4h reminder | User acknowledgment rate from interactive cards |
| **Escalation Response Time** | ≤30 minutes (p95) | Time from escalation trigger to manager action |
| **User Satisfaction** | ≥4.0/5.0 | Survey: "Notifications help me meet deadlines" |
| **SLA Breach Prevention** | ≥90% reduction in missed deadlines | Compare pre/post system deployment |

---

## Open Questions (for Client Validation)

1. **IM Platform Preference**: Does the organization already use DingTalk or WeChat Work as primary collaboration tool?
   - If yes → Use existing platform (no user adoption cost)
   - If no → Recommend DingTalk (better developer experience)

2. **Email Domain**: What domain should be used for outbound emails?
   - Needs DNS access for SPF/DKIM verification
   - Recommendation: Use subdomain like `notify.company.com` or `bidding.company.com`

3. **User Directory**: How are users managed?
   - If using corporate directory (LDAP/AD) → Can sync to IM platform
   - If manual → Need process to map system users to IM users

4. **International Teams**: Are there non-China-based users?
   - If yes → May need hybrid approach (Email primary, IM secondary)
   - If no → IM-first approach is optimal

5. **Notification Preferences**: Should users be able to customize notification channels?
   - MVP: System-defined (IM for urgent, Email for digests)
   - Phase 2: User preference settings

---

## References

### Official Documentation

- [Alibaba Cloud DirectMail](https://www.alibabacloud.com/product/directmail)
- [DingTalk Open Platform](https://open.dingtalk.com/)
- [WeChat Work Developer Center](https://developer.work.weixin.qq.com/)
- [AWS SES (China)](https://www.amazonaws.cn/en/ses/)

### Architecture References

- Project: `docs/03-architecture/service-boundaries.md` (通知中心 service)
- Project: `docs/02-process/sla_raci.md` (SLA requirements)
- Project: `docs/04-security-compliance/rbac.md` (Audit trail requirements)

### Related Decisions

- RPA Integration: `docs/05-automation/rpa/platform_playbooks/` (Submission confirmation notifications)
- Compliance: `docs/04-security-compliance/scraping_policy.md` (Data handling policies)

---

## Appendix: Sample Code

### 1. Notification Service Interface

```python
from abc import ABC, abstractmethod
from enum import Enum
from typing import List, Optional
from datetime import datetime

class NotificationChannel(Enum):
    EMAIL = "email"
    DINGTALK = "dingtalk"
    WECHAT_WORK = "wechat_work"
    CALENDAR = "calendar"

class NotificationPriority(Enum):
    LOW = 0      # Digest emails
    NORMAL = 1   # Standard alerts
    HIGH = 2     # Deadline reminders
    URGENT = 3   # Escalations (multi-channel)

class NotificationService:
    """Abstract notification service with channel routing."""

    def send(
        self,
        user_id: int,
        message: str,
        title: Optional[str] = None,
        channel: NotificationChannel = NotificationChannel.DINGTALK,
        priority: NotificationPriority = NotificationPriority.NORMAL,
        action_buttons: Optional[List[dict]] = None
    ) -> str:
        """
        Send notification to user.

        Returns:
            notification_id for tracking
        """
        # Queue notification for asynchronous processing
        notification_id = self._create_notification_record(
            user_id, message, title, channel, priority
        )

        # Route to appropriate channel handler
        if priority == NotificationPriority.URGENT:
            # Multi-channel redundancy
            self._queue_notification(notification_id, NotificationChannel.DINGTALK)
            self._queue_notification(notification_id, NotificationChannel.EMAIL)
        else:
            self._queue_notification(notification_id, channel)

        return notification_id

    def create_reminder(
        self,
        user_id: int,
        event_title: str,
        event_time: datetime,
        reminder_offsets: List[str]  # e.g., ["-2d", "-1d", "-4h"]
    ) -> str:
        """Create calendar event with reminders."""
        return self._calendar_channel.create_event(
            user_id, event_title, event_time, reminder_offsets
        )

    def send_digest(
        self,
        user_ids: List[int],
        opportunities: List[dict],
        schedule_time: str = "08:00"
    ):
        """Schedule daily digest email."""
        # Aggregate opportunities and queue for scheduled delivery
        pass

    # Private methods omitted for brevity
```

### 2. DingTalk Channel Implementation (Simplified)

```python
import requests
import time
from typing import Optional

class DingTalkChannel:
    """DingTalk notification channel with token management."""

    def __init__(self, corp_id: str, app_key: str, app_secret: str):
        self.corp_id = corp_id
        self.app_key = app_key
        self.app_secret = app_secret
        self._access_token = None
        self._token_expires_at = 0

    def get_access_token(self) -> str:
        """Get cached token or refresh if expired."""
        if time.time() >= self._token_expires_at:
            self._refresh_token()
        return self._access_token

    def _refresh_token(self):
        """Fetch new access token (valid for 2 hours)."""
        url = "https://oapi.dingtalk.com/gettoken"
        params = {"appkey": self.app_key, "appsecret": self.app_secret}
        response = requests.get(url, params=params)
        data = response.json()

        if data.get("errcode") == 0:
            self._access_token = data["access_token"]
            # Refresh 5 minutes before actual expiry (safety margin)
            self._token_expires_at = time.time() + 7200 - 300
        else:
            raise Exception(f"Token refresh failed: {data}")

    def send_message(
        self,
        user_id: str,  # DingTalk user_id (mapped from system user_id)
        message: str,
        title: Optional[str] = None,
        action_buttons: Optional[list] = None
    ):
        """Send message to user (text or interactive card)."""
        token = self.get_access_token()
        url = f"https://oapi.dingtalk.com/topapi/message/corpconversation/asyncsend_v2?access_token={token}"

        # Use interactive card for rich notifications
        if action_buttons:
            msg_body = self._build_action_card(title, message, action_buttons)
        else:
            msg_body = {"msgtype": "text", "text": {"content": message}}

        payload = {
            "agent_id": self.app_key,
            "userid_list": user_id,
            "msg": msg_body
        }

        response = requests.post(url, json=payload)
        return response.json()

    def _build_action_card(self, title: str, message: str, buttons: list) -> dict:
        """Build interactive card with action buttons."""
        return {
            "msgtype": "action_card",
            "action_card": {
                "title": title,
                "text": message,
                "btn_orientation": "0",  # Vertical layout
                "btn_json_list": [
                    {"title": btn["label"], "action_url": btn["url"]}
                    for btn in buttons
                ]
            }
        }
```

### 3. Audit Logging (Webhook Handler)

```python
from flask import Flask, request, jsonify
from datetime import datetime

app = Flask(__name__)

@app.route("/webhooks/directmail/delivery", methods=["POST"])
def handle_directmail_webhook():
    """Handle Alibaba Cloud DirectMail delivery confirmation."""
    data = request.json

    # Extract delivery information
    notification_id = data.get("notification_id")  # Custom tag sent with email
    status = data.get("event_type")  # "delivered", "bounced", "opened"
    timestamp = datetime.utcfromtimestamp(data.get("timestamp"))

    # Update audit log
    update_audit_log(
        notification_id=notification_id,
        status=status,
        delivered_at=timestamp
    )

    return jsonify({"status": "ok"}), 200

@app.route("/webhooks/dingtalk/callback", methods=["POST"])
def handle_dingtalk_webhook():
    """Handle DingTalk message read status callback."""
    data = request.json

    # DingTalk sends encrypted callbacks, decrypt first
    decrypted = decrypt_dingtalk_callback(data)

    if decrypted["EventType"] == "check_url":
        # URL verification handshake
        return jsonify({"msg_signature": "...", "encrypt": "..."})

    elif decrypted["EventType"] == "bpms_task_change":
        # Interactive card button clicked
        notification_id = decrypted["notification_id"]
        action = decrypted["action"]  # e.g., "accept_review"

        update_audit_log(
            notification_id=notification_id,
            status="actioned",
            metadata={"action": action}
        )

        # Trigger business logic (e.g., accept review assignment)
        handle_user_action(notification_id, action)

    return jsonify({"status": "ok"}), 200

def update_audit_log(notification_id: str, status: str, **kwargs):
    """Update audit_log table with delivery confirmation."""
    # SQL: UPDATE audit_log SET status = ?, delivered_at = ? WHERE notification_id = ?
    pass
```

---

**Document Version**: 1.0
**Last Updated**: 2025-10-09
**Owner**: Architecture Team
**Review Cycle**: Quarterly (or upon major platform API changes)
