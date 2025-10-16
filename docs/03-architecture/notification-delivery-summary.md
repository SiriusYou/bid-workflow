# Notification Delivery Decision - Executive Summary

**Date**: 2025-10-09
**Status**: Recommended
**Full Analysis**: See `notification-delivery-decision.md`

---

## Decision

### Multi-Channel Hybrid Approach

| Channel Type | Recommended Solution | Use Cases |
|--------------|---------------------|-----------|
| **Primary (Real-time & Actionable)** | **DingTalk (钉钉)** or WeChat Work (企业微信) | • Opportunity matches (4h SLA)<br>• Review assignments<br>• Deadline alerts (T-4h)<br>• Escalations |
| **Secondary (Digests & Records)** | **Alibaba Cloud DirectMail** | • Daily digest (8:00 AM)<br>• Formal notifications<br>• Email fallback |
| **Calendar** | **Native IM Calendar APIs** | • T-2d, T-1d, T-4h reminders<br>• Bid opening events<br>• Registration deadlines |

**Default Recommendation**: **DingTalk** (superior API documentation + developer experience)

---

## Rationale

### Why DingTalk/WeChat Work?
- ✅ **User Adoption**: >80% Chinese enterprise usage vs. <5% for Slack/Teams
- ✅ **Delivery Confirmation**: Webhook callbacks for audit trail compliance
- ✅ **Calendar Integration**: Programmatic event creation (zero user friction)
- ✅ **Cost**: Effectively free (included in corporate subscription)
- ✅ **Enterprise Features**: Native approval flows align with bid review workflows

### Why Alibaba Cloud DirectMail?
- ✅ **Best Deliverability**: Optimized for China (Tmall Double 11 infrastructure)
- ✅ **Compliance**: ICP-ready, data sovereignty guaranteed
- ✅ **Cost**: ~¥0-15/month (free tier: 2,000 emails/day)
- ✅ **Audit Trail**: Webhook confirmations for delivery/bounce/open

### Why NOT Alternatives?
- ❌ **SendGrid**: GFW delays, data sovereignty issues
- ❌ **Self-hosted SMTP**: IP reputation maintenance nightmare
- ❌ **Slack/Teams**: Blocked/slow in China, minimal adoption
- ❌ **iCal files**: Manual import friction, SLA risk

---

## Cost Analysis (MVP: 15k notifications/month)

| Service | Monthly Cost | Notes |
|---------|--------------|-------|
| Alibaba Cloud DirectMail | ~¥0-15 (~$0-2) | Free tier likely covers MVP |
| DingTalk/WeChat Work | ¥0 | Included in corporate subscription |
| **Total** | **~¥0-20 (~$0-3)** | Negligible cost |

**Conclusion**: Decision driven by reliability, compliance, and UX—not cost.

---

## Implementation Priority

### Phase 1: Email Foundation (Week 1-2)
- Provision DirectMail, configure webhooks
- Daily digest emails (8:00 AM)
- Audit logging (queued → sent → delivered)

### Phase 2: IM Integration (Week 3-4)
- Create DingTalk/WeChat Work internal app
- Real-time opportunity alerts (<4h)
- Interactive review assignment cards

### Phase 3: Calendar Reminders (Week 5)
- T-2d, T-1d, T-4h deadline reminders
- Bid opening event creation
- Automatic reminder push notifications

### Phase 4: Escalation & Multi-Channel (Week 6)
- Multi-channel redundancy (IM + Email for urgent alerts)
- Manager escalation rules (unacknowledged reviews)
- SLA breach prevention logic

---

## Success Metrics (3-Month Target)

| Metric | Target |
|--------|--------|
| Email Delivery Rate | ≥98% |
| IM Delivery Rate | ≥99% |
| Notification Latency (p95) | ≤5 min |
| Calendar Reminder Effectiveness | ≥95% acknowledgment |
| SLA Breach Reduction | ≥90% reduction in missed deadlines |

---

## Key Architecture Principles

1. **Abstraction Layer**: Business logic never calls provider APIs directly
2. **Asynchronous Processing**: All notifications via message queue (handles bursts, retries)
3. **Delivery Confirmation**: Webhook-driven audit trail (queued → sent → delivered → read)
4. **Multi-Channel Redundancy**: Critical alerts sent via IM + Email simultaneously

---

## Open Questions for Client

1. **IM Platform**: Already using DingTalk or WeChat Work?
   - Yes → Use existing platform (zero adoption cost)
   - No → Recommend DingTalk (better developer UX)

2. **Email Domain**: Which domain for outbound emails? (Needs DNS access for SPF/DKIM)

3. **User Directory**: LDAP/AD sync available for user mapping?

4. **International Teams**: Non-China users require email-first approach?

---

## Next Steps

1. **Client Decision Meeting**: Validate IM platform choice (DingTalk vs. WeChat Work)
2. **Provision Accounts**: Alibaba Cloud DirectMail + IM corporate app
3. **Start Phase 1**: Email foundation (Week 1-2)
4. **Architecture Review**: Notification service abstraction layer design

---

## References

- Full Analysis: `/docs/03-architecture/notification-delivery-decision.md`
- Service Boundaries: `/docs/03-architecture/service-boundaries.md` (通知中心)
- SLA Requirements: `/docs/02-process/sla_raci.md`
- Audit Requirements: `/docs/04-security-compliance/rbac.md`

---

**Document Owner**: Architecture Team
**Review Cycle**: Quarterly
