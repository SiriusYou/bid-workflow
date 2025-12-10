# Implementation Plan: Opportunity Aggregation & Subscription System

**Branch**: `001-opportunity-aggregation-subscription` | **Date**: 2025-10-18 | **Spec**: [spec.md](./spec.md)
**Input**: Feature specification from `/specs/001-opportunity-aggregation-subscription/spec.md`

**Note**: This template is filled in by the `/speckit.plan` command. See `.specify/templates/commands/plan.md` for the execution workflow.

## Summary

Implement opportunity aggregation & subscription system to automate discovery and filtering of tender opportunities from 4 Chinese government procurement platforms (CCGP Central, Shanghai ZFCG, Guangdong ZFCG, Beijing GGZY). System enables keyword/region-based subscriptions with real-time notifications, incremental polling to minimize overhead, ML-powered recommendations, and RPA intervention queuing for 2FA/CAPTCHA challenges. Expected scale: 200K-500K opportunities after 1 year with 30-minute aggregation intervals.

**Technical Approach**: APScheduler-based incremental polling with platform_poll_state tracking, PostgreSQL full-text search with GIN indexes, Redis-backed RPA pause state, Celery async processing for notifications/ML scoring, DingTalk/Email delivery with calendar integration fallback.

## Technical Context

**Language/Version**: Python 3.10+
**Primary Dependencies**: FastAPI (async web framework), SQLAlchemy 2.0 (ORM with asyncpg), APScheduler (cron-based scheduling), Celery (background jobs), Redis 7+ (cache/session/RPA state), Playwright (RPA automation), React 18+ with TypeScript 5+ (frontend), Ant Design 5+ (UI components)
**Storage**: PostgreSQL 14+ (primary database with JSONB metadata, full-text search via GIN indexes), Redis (cache/session/ephemeral RPA state), MinIO/S3 (document storage)
**Testing**: pytest (unit/integration), Playwright (E2E RPA flows on sandbox platforms), contract tests (API endpoints, platform interfaces - MANDATORY per constitution)
**Target Platform**: Linux server (Docker/Kubernetes), Web browsers (Chrome/Firefox/Safari for React dashboard)
**Project Type**: Web application (backend + frontend)
**Performance Goals**:

- Aggregation: 30-minute polling intervals across 4 platforms, <10s per platform response time (healthy threshold per FR-029)
- API endpoints: <200ms p95 response time (per constitution IV)
- Full-text search: <1s for keyword queries with pagination
- Subscription matching: Process 1000 opportunities/minute during aggregation bursts
- ML scoring: <500ms per opportunity evaluation (Celery async)

**Constraints**:

- Platform compliance: Respect rate limits, never bypass security (per `scraping_policy.md`)
- SLA adherence: 24h screening SLA (per `sla_raci.md`)
- RPA timeout: 180-second hard limit for manual intervention (per FR-030)
- Calendar fallback: Zero retry on calendar API failures (per FR-032)
- Data retention: 90 days detailed platform metrics, 2 years daily aggregates (per FR-036)

**Scale/Scope**:

- Opportunities: 200K-500K after 1 year (per FR-005 clarification)
- Subscriptions: 50-100 active subscriptions per user, 100 concurrent users (per constitution IV)
- Platforms: 4 baseline (CCGP, Shanghai/Guangdong/Beijing ZFCG), extensible architecture for future additions
- Database: Partition strategy required for opportunity table at 500K+ rows
- Search index: GIN index optimization for Chinese full-text search with tsvector

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### I. Test-First Development ✅ COMPLIANT

- **Contract Tests Required**: Platform integration interfaces (4 platforms), API endpoints (subscription CRUD, opportunity search)
- **Integration Tests Required**: Aggregation workflow, subscription matching, notification delivery, RPA intervention queue
- **Unit Tests Required**: Deduplication logic, validation rules, priority scoring formula (FR-030), match rate calculation (FR-033), anomaly detection (FR-034)
- **E2E Tests Required**: Full aggregation → subscription → notification flow on sandbox platforms
- **Compliance Tests Required**: RBAC permission checks (project-level access), audit logging verification
- **Coverage Target**: ≥80% for business logic, 100% for priority scoring and validation paths

### II. Code Quality Standards ✅ COMPLIANT

- **Single Responsibility**: Separate services for aggregation, subscription management, notification delivery
- **Boring Solutions**: APScheduler for cron (not complex orchestration), PostgreSQL GIN indexes (not custom search engine)
- **Clear Intent**: Explicit state machine for platform_poll_state, documented exponential priority formula
- **Incremental Commits**: Feature breakdown supports small, testable commits per service boundary
- **No Premature Optimization**: Start with single-table opportunity storage, partition only when measured need arises

### III. User Experience Consistency ✅ COMPLIANT

- **Dashboard First**: Opportunity tracking via Ant Design table with keyword/region filters
- **SLA Visibility**: 24h screening SLA countdown displayed per opportunity
- **Unified Patterns**: Warning badge for validation failures (FR-031), INFO/WARNING/CRITICAL severity tiers (FR-034)
- **Error Messaging**: Validation errors array with specific failure reasons (FR-031)
- **Notification Consistency**: DingTalk/Email templates with calendar .ics fallback (FR-032)

### IV. Performance & SLA Compliance ✅ COMPLIANT

- **API Response Times**: <200ms p95 target aligned with constitution
- **Background Jobs**: Celery for async ML scoring (<500ms per opportunity), notification delivery
- **Scalability**: 200K-500K opportunity target with partition planning, 1000 opp/min processing during bursts
- **Database Queries**: GIN index for full-text search, pagination mandatory for list endpoints
- **Platform Integration**: Respect rate limits (official APIs > scraping > RPA per `scraping_policy.md`)
- **SLA Tracking**: 24h screening SLA with escalation at 90% threshold

### V. Security & Compliance First ✅ COMPLIANT

- **RBAC Enforcement**: Project-level access for subscription management (BidManager role required)
- **Audit Logging**: All aggregation runs, subscription CRUD, RPA interventions logged with actor/action/timestamp
- **Platform Compliance**: Never bypass security controls (per `scraping_policy.md`), encrypted RPA session storage
- **Human-in-Loop**: RPA intervention queue requires manual operator input for 2FA/CAPTCHA (FR-030)
- **Input Validation**: Opportunity validation with validation_errors tracking (FR-031), SQL injection protection via SQLAlchemy ORM
- **Secrets Management**: Platform credentials via environment variables or Vault integration

### VI. Observability & Audit Trails ✅ COMPLIANT

- **Structured Logging**: JSON logs with correlation IDs for aggregation runs, platform health status transitions
- **Metrics Collection**: Platform health metrics every 60 minutes (FR-036), 90-day detailed + 2-year aggregate retention
- **Error Tracking**: Platform failures logged with last_poll_error, automatic reset after 3 consecutive failures (FR-037)
- **RPA Audit Trail**: Screenshot naming convention `<platform>/<step>_<YYYYMMDD-HHMMSS>_<status>.png`
- **Version Tracking**: N/A for this feature (no document versioning)
- **Escalation Paths**: RPA timeout escalation via intervention queue priority scoring (FR-030)
- **Alerting**: Platform degraded/failing status triggers real-time alerts
- **Compliance Reports**: Audit logs exportable for aggregation compliance reviews

### Service Boundary Compliance ✅ COMPLIANT

This feature belongs to **Service 1: Opportunity Management** (Aggregation, deduplication, subscriptions)

**Cross-Service Integration Points**:

- **Service 7 (Notification Center)**: DingTalk/Email/Calendar notifications for subscription matches
- **Service 5 (Submission & Receipt)**: RPA intervention queue consumed by submission workflows
- **Service 6 (Compliance & Audit)**: Audit logging integration for all operations

**No Violations**: Feature respects service boundaries with well-defined APIs

## Project Structure

### Documentation (this feature)

```text
specs/[###-feature]/
├── plan.md              # This file (/speckit.plan command output)
├── research.md          # Phase 0 output (/speckit.plan command)
├── data-model.md        # Phase 1 output (/speckit.plan command)
├── quickstart.md        # Phase 1 output (/speckit.plan command)
├── contracts/           # Phase 1 output (/speckit.plan command)
└── tasks.md             # Phase 2 output (/speckit.tasks command - NOT created by /speckit.plan)
```

### Source Code (repository root)

```text
backend/
├── src/
│   ├── models/
│   │   ├── opportunity.py          # Opportunity entity (SQLAlchemy model)
│   │   ├── subscription.py         # Subscription entity
│   │   ├── platform_poll_state.py  # Platform polling state tracker
│   │   └── rpa_intervention.py     # RPA intervention queue
│   ├── services/
│   │   ├── aggregation/
│   │   │   ├── scheduler.py        # APScheduler cron setup
│   │   │   ├── platform_adapter.py # Base class for platform integrations
│   │   │   ├── ccgp_adapter.py     # CCGP Central integration
│   │   │   ├── shanghai_adapter.py # Shanghai ZFCG integration
│   │   │   ├── guangdong_adapter.py# Guangdong ZFCG integration
│   │   │   └── beijing_adapter.py  # Beijing GGZY integration
│   │   ├── subscription/
│   │   │   ├── matcher.py          # Subscription matching engine
│   │   │   └── analytics.py        # Match rate calculation (FR-033)
│   │   ├── validation/
│   │   │   └── validator.py        # Opportunity validation rules (FR-031)
│   │   ├── ml/
│   │   │   └── recommender.py      # ML scoring service (FR-035)
│   │   └── notification/
│   │       └── dispatcher.py       # DingTalk/Email/Calendar delivery
│   ├── api/
│   │   ├── routes/
│   │   │   ├── opportunities.py    # Opportunity search/list endpoints
│   │   │   ├── subscriptions.py    # Subscription CRUD endpoints
│   │   │   └── platforms.py        # Platform health status endpoints
│   │   └── schemas/
│   │       ├── opportunity.py      # Pydantic request/response schemas
│   │       └── subscription.py
│   └── tasks/
│       ├── aggregation.py          # Celery task for platform polling
│       ├── matching.py             # Celery task for subscription matching
│       └── notification.py         # Celery task for notification delivery
└── tests/
    ├── contract/
    │   ├── test_ccgp_api.py        # CCGP platform contract tests
    │   ├── test_shanghai_api.py
    │   ├── test_guangdong_api.py
    │   └── test_beijing_api.py
    ├── integration/
    │   ├── test_aggregation_flow.py # End-to-end aggregation workflow
    │   ├── test_subscription_matching.py
    │   └── test_notification_delivery.py
    └── unit/
        ├── test_deduplication.py   # Deduplication logic tests
        ├── test_priority_scoring.py# FR-030 priority formula tests
        ├── test_match_rate.py      # FR-033 match rate calculation tests
        └── test_anomaly_detection.py# FR-034 budget anomaly tests

frontend/
├── src/
│   ├── components/
│   │   ├── OpportunityTable.tsx    # Main opportunity listing with filters
│   │   ├── SubscriptionForm.tsx    # Keyword/region subscription creation
│   │   ├── ValidationBadge.tsx     # Warning badge for FR-031
│   │   └── PlatformHealth.tsx      # Platform status indicators (FR-029)
│   ├── pages/
│   │   ├── OpportunityDashboard.tsx# Main dashboard page
│   │   └── SubscriptionManager.tsx # Subscription management page
│   └── services/
│       ├── opportunityService.ts   # API client for opportunities
│       └── subscriptionService.ts  # API client for subscriptions
└── tests/
    └── e2e/
        └── test_subscription_flow.spec.ts # Playwright E2E: create subscription → receive notification
```

**Structure Decision**: Web application structure selected (Option 2) due to React frontend + FastAPI backend architecture. Backend follows service-oriented design with clear separation: models (entities), services (business logic), api (HTTP layer), tasks (async Celery jobs). Frontend uses component-based React with TypeScript for type safety. Test organization follows constitution mandates: contract (platform APIs), integration (workflows), unit (business logic), E2E (user journeys).

## Complexity Tracking

*Fill ONLY if Constitution Check has violations that must be justified*

**No violations**: All constitution principles satisfied. No complexity justifications required.

---

## Planning Complete ✅

**Date Completed**: 2025-10-18
**Branch**: 001-opportunity-aggregation-subscription

### Artifacts Generated

✅ **Phase 0: Research**

- `research.md` - 6 key architectural decisions documented with trade-off analysis

✅ **Phase 1: Design & Contracts**

- `data-model.md` - 7 entities with full schema definitions and ERD
- `contracts/opportunities-api.yaml` - OpenAPI 3.1 spec for opportunity endpoints
- `contracts/subscriptions-api.yaml` - OpenAPI 3.1 spec for subscription management
- `contracts/platforms-api.yaml` - OpenAPI 3.1 spec for platform health monitoring
- `quickstart.md` - Developer onboarding guide with setup steps and troubleshooting

### Constitution Re-Validation

All 6 core principles remain compliant after design phase:

1. ✅ **Test-First Development**: Contract/integration/unit/E2E/compliance test strategy defined
2. ✅ **Code Quality Standards**: Service-oriented design with clear separation of concerns
3. ✅ **UX Consistency**: Dashboard-first approach with unified notification patterns
4. ✅ **Performance & SLA Compliance**: <200ms API targets, 24h screening SLA support
5. ✅ **Security & Compliance First**: RBAC enforcement, audit logging, platform compliance
6. ✅ **Observability & Audit Trails**: Structured logging, 60-minute metrics, escalation paths

### Implementation Readiness

**Ready for /speckit.tasks**:

- 37 functional requirements (FR-001 through FR-037) fully specified
- 6 user stories with acceptance criteria
- 10 clarification Q&A pairs integrated
- Complete data model with 7 entities
- 3 API contracts covering 13 endpoints
- Testing strategy with 4 test categories defined

**Estimated Implementation Effort** (per plan structure):

- Phase 1 (Core Aggregation): 5-7 days
- Phase 2 (Subscription Matching): 3-4 days
- Phase 3 (Platform Health Monitoring): 4-5 days
- Phase 4 (RPA Intervention Queue): 3-4 days
- Phase 5 (Testing & Integration): 5-6 days

**Total**: ~20-26 developer-days for full implementation + testing

### Next Command

```bash
/speckit.tasks
```

This will generate `tasks.md` with dependency-ordered implementation tasks based on the planning artifacts.
