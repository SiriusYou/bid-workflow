# Tasks: Opportunity Aggregation & Subscription System

**Input**: Design documents from `/specs/001-opportunity-aggregation-subscription/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: Contract tests are included per project requirements. All tests must be written FIRST and must FAIL before implementation (TDD approach).

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`
- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1-US6)
- Include exact file paths in descriptions

## Path Conventions (Web Application)
- Backend: `backend/src/`
- Frontend: `frontend/src/`
- Tests: `backend/tests/`
- Database: `docs/03-architecture/data-model/schema.sql` (already complete)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and basic structure

- [ ] T001 Create backend directory structure: `backend/src/{models,services,api,tasks}/`
- [ ] T002 Create frontend directory structure: `frontend/src/{components,pages,services}/`
- [ ] T003 [P] Initialize Python project with FastAPI, SQLAlchemy 2.0, Celery dependencies in `backend/requirements.txt`
- [ ] T004 [P] Initialize React+TypeScript project with Vite, Ant Design 5+ in `frontend/package.json`
- [ ] T005 [P] Configure pytest and contract testing framework in `backend/pytest.ini`
- [ ] T006 [P] Configure ESLint, Prettier, and Vitest in `frontend/`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [ ] T007 Apply database schema from `docs/03-architecture/data-model/schema.sql` to PostgreSQL
- [ ] T008 [P] Implement database connection and session management in `backend/src/database.py`
- [ ] T009 [P] Setup JWT authentication middleware in `backend/src/auth/middleware.py`
- [ ] T010 [P] Implement RBAC permission decorators in `backend/src/auth/permissions.py` (BidManager, Viewer roles)
- [ ] T011 [P] Create base Pydantic schemas in `backend/src/api/schemas/base.py` (pagination, error responses)
- [ ] T012 [P] Setup FastAPI app with CORS, error handlers in `backend/src/api/main.py`
- [ ] T013 [P] Configure Celery worker and Redis connection in `backend/src/tasks/celery_app.py`
- [ ] T014 [P] Setup APScheduler for cron jobs in `backend/src/services/aggregation/scheduler.py`
- [ ] T015 [P] Implement audit logging service in `backend/src/services/audit_log.py` (FR-025)
- [ ] T016 [P] Create base API client service in `frontend/src/services/api-client.ts` (auth headers, error handling)
- [ ] T017 [P] Setup React Router and layout components in `frontend/src/App.tsx`

**Checkpoint**: Foundation ready - user story implementation can now begin in parallel

---

## Phase 3: User Story 1 - Discover New Tender Opportunities (Priority: P1) 🎯 MVP

**Goal**: Automatically discover and aggregate opportunities from 4 government procurement platforms every 30 minutes

**Independent Test**: Configure platform workers, trigger scheduled crawl, verify opportunities in database

### Contract Tests for User Story 1

**NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [ ] T018 [P] [US1] Contract test for CCGP platform adapter in `backend/tests/contract/test_ccgp_adapter.py`
- [ ] T019 [P] [US1] Contract test for Shanghai ZFCG adapter in `backend/tests/contract/test_shanghai_adapter.py`
- [ ] T020 [P] [US1] Contract test for Guangdong ZFCG adapter in `backend/tests/contract/test_guangdong_adapter.py`
- [ ] T021 [P] [US1] Contract test for Beijing GGZY adapter in `backend/tests/contract/test_beijing_adapter.py`

### Integration Tests for User Story 1

- [ ] T022 [US1] Integration test for full aggregation workflow in `backend/tests/integration/test_aggregation_flow.py`
- [ ] T023 [US1] Integration test for deduplication logic in `backend/tests/integration/test_deduplication.py`

### Implementation for User Story 1

**Models**:
- [ ] T024 [P] [US1] Create Opportunity model in `backend/src/models/opportunity.py` (SQLAlchemy model per schema.sql lines 59-86)
- [ ] T025 [P] [US1] Create PlatformPollState model in `backend/src/models/platform_poll_state.py` (per schema.sql lines 102-128)

**Services - Platform Adapters**:
- [ ] T026 [P] [US1] Implement base PlatformAdapter class in `backend/src/services/aggregation/platform_adapter.py` (abstract methods: fetch, parse, validate)
- [ ] T027 [P] [US1] Implement CCGP adapter in `backend/src/services/aggregation/ccgp_adapter.py` (HTML parsing, opportunity extraction)
- [ ] T028 [P] [US1] Implement Shanghai ZFCG adapter in `backend/src/services/aggregation/shanghai_adapter.py`
- [ ] T029 [P] [US1] Implement Guangdong ZFCG adapter in `backend/src/services/aggregation/guangdong_adapter.py`
- [ ] T030 [P] [US1] Implement Beijing GGZY adapter in `backend/src/services/aggregation/beijing_adapter.py`

**Services - Core Logic**:
- [ ] T031 [US1] Implement deduplication service in `backend/src/services/aggregation/deduplicator.py` (md5 composite hash per FR-002)
- [ ] T032 [US1] Implement validation service in `backend/src/services/validation/validator.py` (FR-031 validation_errors tracking)
- [ ] T033 [US1] Implement aggregation orchestrator in `backend/src/services/aggregation/orchestrator.py` (poll all platforms, dedupe, insert)
- [ ] T034 [US1] Configure APScheduler cron job in `backend/src/services/aggregation/scheduler.py` (30-minute intervals, FR-001)

**Celery Tasks**:
- [ ] T035 [US1] Create Celery task for single platform aggregation in `backend/src/tasks/aggregation.py`
- [ ] T036 [US1] Add platform health metrics collection task in `backend/src/tasks/health_monitoring.py` (FR-029, FR-036)

**Logging & Monitoring**:
- [ ] T037 [US1] Add audit logging for aggregation events in aggregation orchestrator (opportunity_discovered, aggregation_failed)
- [ ] T038 [US1] Implement platform poll state updates with consecutive failure tracking (FR-037 automatic reset after 3 failures)

**Checkpoint**: At this point, User Story 1 should be fully functional - opportunities auto-discovered from 4 platforms every 30 minutes

---

## Phase 4: User Story 2 - Subscribe to Relevant Opportunities (Priority: P1)

**Goal**: Enable users to create keyword/region-based subscription filters to match relevant opportunities

**Independent Test**: Create subscription with filters, add matching/non-matching opportunities, verify matches created

### Contract Tests for User Story 2

- [ ] T039 [P] [US2] Contract test for subscription CRUD endpoints in `backend/tests/contract/test_subscriptions_api.py`
- [ ] T040 [US2] Contract test for subscription matching logic in `backend/tests/contract/test_subscription_matcher.py`

### Integration Tests for User Story 2

- [ ] T041 [US2] Integration test for subscription matching workflow in `backend/tests/integration/test_subscription_matching.py`
- [ ] T042 [US2] Integration test for match rate calculation in `backend/tests/integration/test_match_analytics.py` (FR-033)

### Implementation for User Story 2

**Models**:
- [ ] T043 [P] [US2] Create Subscription model in `backend/src/models/subscription.py` (per schema.sql lines 218-232)
- [ ] T044 [P] [US2] Create SubscriptionMatch model in `backend/src/models/subscription_match.py` (per schema.sql lines 244-256)

**Backend API**:
- [ ] T045 [P] [US2] Create Pydantic schemas for subscriptions in `backend/src/api/schemas/subscription.py` (CreateSubscriptionRequest, UpdateSubscriptionRequest, SubscriptionDetail)
- [ ] T046 [US2] Implement subscription CRUD service in `backend/src/services/subscription/crud.py` (create, update, delete with RBAC checks)
- [ ] T047 [US2] Implement subscription matching engine in `backend/src/services/subscription/matcher.py` (keyword/region/budget filters with AND logic per FR-011)
- [ ] T048 [US2] Implement match rate calculator in `backend/src/services/subscription/analytics.py` (FR-033: matches_7d / opportunities_7d * 100%)
- [ ] T049 [US2] Implement subscription routes in `backend/src/api/routes/subscriptions.py` (GET /subscriptions, POST /subscriptions, PATCH /subscriptions/{id}, DELETE /subscriptions/{id}, GET /subscriptions/{id}/analytics)
- [ ] T050 [US2] Add GIN index usage for keyword matching in subscription matcher (PostgreSQL full-text search per research.md)

**Celery Tasks**:
- [ ] T051 [US2] Create Celery task for async subscription matching in `backend/src/tasks/matching.py` (trigger after aggregation completes)

**Frontend**:
- [ ] T052 [P] [US2] Create SubscriptionForm component in `frontend/src/components/SubscriptionForm.tsx` (keyword/region/budget inputs, notification preferences)
- [ ] T053 [P] [US2] Create SubscriptionList component in `frontend/src/components/SubscriptionList.tsx` (display active subscriptions with match counts)
- [ ] T054 [US2] Create subscription API service in `frontend/src/services/subscriptionService.ts` (CRUD operations)
- [ ] T055 [US2] Create SubscriptionManager page in `frontend/src/pages/SubscriptionManager.tsx` (manage all user subscriptions)

**Checkpoint**: At this point, User Stories 1 AND 2 work independently - opportunities discovered and matched to subscriptions

---

## Phase 5: User Story 3 - Receive Real-time and Digest Notifications (Priority: P1)

**Goal**: Deliver notifications via email, DingTalk, and calendar based on user preferences (realtime/digest)

**Independent Test**: Create subscription with notification modes, trigger matches, verify delivery timing and channels

### Contract Tests for User Story 3

- [ ] T056 [P] [US3] Contract test for DingTalk API integration in `backend/tests/contract/test_dingtalk_api.py`
- [ ] T057 [P] [US3] Contract test for email service integration in `backend/tests/contract/test_email_service.py`

### Integration Tests for User Story 3

- [ ] T058 [US3] Integration test for notification delivery workflow in `backend/tests/integration/test_notification_delivery.py`
- [ ] T059 [US3] Integration test for calendar fallback logic in `backend/tests/integration/test_calendar_fallback.py` (FR-032)

### Implementation for User Story 3

**Services - Notification Channels**:
- [ ] T060 [P] [US3] Implement DingTalk notification service in `backend/src/services/notification/dingtalk.py` (webhook API integration per FR-015)
- [ ] T061 [P] [US3] Implement email notification service in `backend/src/services/notification/email.py` (Alibaba Cloud DirectMail integration)
- [ ] T062 [P] [US3] Implement calendar service in `backend/src/services/notification/calendar.py` (DingTalk/WeChat Work calendar APIs with immediate email fallback per FR-032)

**Services - Core Notification Logic**:
- [ ] T063 [US3] Implement notification dispatcher in `backend/src/services/notification/dispatcher.py` (route to channels, handle retries per FR-016)
- [ ] T064 [US3] Implement digest aggregator in `backend/src/services/notification/digest.py` (batch matches for daily/weekly digests)
- [ ] T065 [US3] Implement notification deduplication logic in dispatcher (prevent duplicate notifications when opportunity matches multiple subscriptions per FR-017)

**Celery Tasks**:
- [ ] T066 [US3] Create Celery task for realtime notification delivery in `backend/src/tasks/notification.py` (trigger within 4 hours per FR-013)
- [ ] T067 [US3] Create Celery periodic task for digest delivery in `backend/src/tasks/notification.py` (scheduled at user-specified time per FR-014)

**Audit & Monitoring**:
- [ ] T068 [US3] Add audit logging for notification events (notification_sent, notification_failed, calendar_fallback)
- [ ] T069 [US3] Implement retry logic with exponential backoff for failed notifications (up to 3 retries per FR-016)

**Checkpoint**: At this point, User Stories 1, 2, AND 3 work together - full discovery → matching → notification flow

---

## Phase 6: User Story 4 - Manage Subscription Lifecycle (Priority: P2)

**Goal**: Allow users to pause, edit, delete subscriptions while preserving historical match data

**Independent Test**: Create subscription, modify filters, pause/resume, verify match behavior changes while historical matches remain accessible

### Contract Tests for User Story 4

- [ ] T070 [US4] Contract test for subscription update endpoint in `backend/tests/contract/test_subscription_updates.py`

### Integration Tests for User Story 4

- [ ] T071 [US4] Integration test for subscription lifecycle transitions in `backend/tests/integration/test_subscription_lifecycle.py`

### Implementation for User Story 4

**Backend Enhancements**:
- [ ] T072 [US4] Add subscription activation/deactivation logic in `backend/src/services/subscription/crud.py` (update is_active field)
- [ ] T073 [US4] Add historical match preservation on deletion in `backend/src/services/subscription/crud.py` (soft delete, maintain FK integrity per FR-027)
- [ ] T074 [US4] Add filter update validation in subscription CRUD service (keyword count 1-10, budget validation)

**Frontend Enhancements**:
- [ ] T075 [US4] Add pause/resume toggle to SubscriptionList component (update is_active via API)
- [ ] T076 [US4] Add edit functionality to SubscriptionForm component (pre-populate existing values)
- [ ] T077 [US4] Add delete confirmation modal to SubscriptionList component (with audit trail preservation notice)

**Checkpoint**: User Story 4 complete - subscription management with full lifecycle controls

---

## Phase 7: User Story 5 - View Opportunity Dashboard (Priority: P2)

**Goal**: Provide searchable, filterable dashboard to browse all discovered opportunities

**Independent Test**: Populate database with diverse opportunities, use search/filter UI controls, verify results match query parameters

### Contract Tests for User Story 5

- [ ] T078 [P] [US5] Contract test for opportunity list endpoint in `backend/tests/contract/test_opportunities_api.py`
- [ ] T079 [US5] Contract test for opportunity search functionality in `backend/tests/contract/test_opportunity_search.py`

### Integration Tests for User Story 5

- [ ] T080 [US5] Integration test for opportunity dashboard workflow in `backend/tests/integration/test_opportunity_dashboard.py`

### Implementation for User Story 5

**Backend API**:
- [ ] T081 [P] [US5] Create Pydantic schemas for opportunities in `backend/src/api/schemas/opportunity.py` (OpportunitySummary, OpportunityDetail, OpportunityListResponse)
- [ ] T082 [US5] Implement opportunity query service in `backend/src/services/opportunity/query.py` (keyword search, filters, pagination per FR-018-FR-021)
- [ ] T083 [US5] Implement opportunity routes in `backend/src/api/routes/opportunities.py` (GET /opportunities, GET /opportunities/{id}, GET /opportunities/{id}/validation-errors)
- [ ] T084 [US5] Add PostgreSQL GIN index queries for full-text search in query service (to_tsvector for Chinese content)

**Frontend Dashboard**:
- [ ] T085 [P] [US5] Create OpportunityTable component in `frontend/src/components/OpportunityTable.tsx` (Ant Design Table with sorting, filters)
- [ ] T086 [P] [US5] Create ValidationBadge component in `frontend/src/components/ValidationBadge.tsx` (warning badge for FR-031 validation-failed status)
- [ ] T087 [P] [US5] Create opportunity API service in `frontend/src/services/opportunityService.ts` (list, get, search operations)
- [ ] T088 [US5] Create OpportunityDashboard page in `frontend/src/pages/OpportunityDashboard.tsx` (main listing page with keyword/region/platform/budget/date filters)
- [ ] T089 [US5] Add keyword search input with debounce to OpportunityTable component (FR-019 full-text search)
- [ ] T090 [US5] Add platform/status/date range filters to OpportunityDashboard page (FR-020 multi-filter support)

**Checkpoint**: User Story 5 complete - full opportunity browsing and search capability

---

## Phase 8: User Story 6 - Convert Opportunity to Bid Project (Priority: P3)

**Goal**: Convert matched opportunity into active bid project with metadata carryover

**Independent Test**: Select opportunity, trigger conversion, verify new bid project created with copied metadata

### Contract Tests for User Story 6

- [ ] T091 [US6] Contract test for opportunity conversion endpoint in `backend/tests/contract/test_opportunity_conversion.py`

### Integration Tests for User Story 6

- [ ] T092 [US6] Integration test for opportunity-to-tender conversion workflow in `backend/tests/integration/test_opportunity_conversion.py`

### Implementation for User Story 6

**Backend Conversion Logic**:
- [ ] T093 [US6] Implement conversion service in `backend/src/services/opportunity/converter.py` (create tender record, copy metadata per FR-022)
- [ ] T094 [US6] Add duplicate conversion check in converter (prevent re-conversion per FR-024)
- [ ] T095 [US6] Add POST /opportunities/{id}/convert endpoint in `backend/src/api/routes/opportunities.py` (BidManager role required per FR-022)
- [ ] T096 [US6] Update opportunity status to "converted" and link to tender_id in converter (FR-023)

**Frontend Conversion UI**:
- [ ] T097 [US6] Add "Convert to Bid Project" button to OpportunityTable component (visible only for BidManager role)
- [ ] T098 [US6] Create ConversionModal component in `frontend/src/components/ConversionModal.tsx` (show metadata preview before conversion)
- [ ] T099 [US6] Add converted status display to OpportunityTable component (show link to created bid project)

**Audit & Logging**:
- [ ] T100 [US6] Add audit logging for opportunity conversions (opportunity_converted event with tender_id)

**Checkpoint**: User Story 6 complete - full workflow from discovery to bid project creation

---

## Phase 9: Platform Health Monitoring (Cross-Cutting)

**Goal**: Monitor platform health status and provide admin dashboard for platform management

**Independent Test**: Trigger platform polls, verify health metrics collected, check status transitions

### Contract Tests for Platform Monitoring

- [ ] T101 [US7] Contract test for platform health endpoints in `backend/tests/contract/test_platforms_api.py`

### Integration Tests for Platform Monitoring

- [ ] T102 [US7] Integration test for health metrics collection in `backend/tests/integration/test_platform_health.py`

### Implementation for Platform Monitoring

**Models**:
- [ ] T103 [P] [US7] Create PlatformHealthMetrics model in `backend/src/models/platform_health_metrics.py` (per schema.sql lines 266-278)
- [ ] T104 [P] [US7] Create PlatformHealthMetricsDaily model in `backend/src/models/platform_health_metrics_daily.py` (per schema.sql lines 284-296)

**Backend Services**:
- [ ] T105 [US7] Implement health metrics collector in `backend/src/services/monitoring/health_collector.py` (response time, success rate, HTML validation per FR-029)
- [ ] T106 [US7] Implement health status calculator in `backend/src/services/monitoring/health_calculator.py` (worst-state aggregation logic)
- [ ] T107 [US7] Implement daily metrics aggregator in `backend/src/services/monitoring/aggregator.py` (min/max/avg calculation per FR-036)
- [ ] T108 [US7] Create Pydantic schemas for platform health in `backend/src/api/schemas/platform.py` (PlatformHealth, PlatformHealthDetail)
- [ ] T109 [US7] Implement platform routes in `backend/src/api/routes/platforms.py` (GET /platforms, GET /platforms/{platform}/health, POST /platforms/{platform}/poll-state)

**Celery Tasks**:
- [ ] T110 [US7] Create Celery periodic task for metrics collection in `backend/src/tasks/health_monitoring.py` (60-minute intervals per FR-036)
- [ ] T111 [US7] Create Celery daily task for metrics aggregation in `backend/src/tasks/health_monitoring.py` (compute daily min/max/avg)
- [ ] T112 [US7] Create Celery daily task for cleanup in `backend/src/tasks/health_monitoring.py` (delete detailed metrics >90 days per cleanup_old_platform_metrics function)

**Frontend Dashboard**:
- [ ] T113 [P] [US7] Create PlatformHealth component in `frontend/src/components/PlatformHealth.tsx` (status indicators: healthy/degraded/failing)
- [ ] T114 [US7] Create PlatformDashboard page in `frontend/src/pages/PlatformDashboard.tsx` (admin view with health metrics, manual reset controls)

**Checkpoint**: Platform health monitoring complete with 60-minute metrics collection and 90-day/2-year retention

---

## Phase 10: RPA Intervention Queue (Advanced Feature)

**Goal**: Manage human-in-loop interventions for RPA tasks requiring 2FA/CAPTCHA input

**Independent Test**: Create intervention queue entry, verify priority scoring, resolve via operator input

### Implementation for RPA Intervention Queue

**Models**:
- [ ] T115 [US8] Create RPAInterventionQueue model in `backend/src/models/rpa_intervention.py` (per schema.sql lines 140-174)

**Backend Services**:
- [ ] T116 [US8] Implement priority score calculator in `backend/src/services/rpa/priority_calculator.py` (FR-030 weighted formula: timeout 40% + deadline 40% + failure rate 20%)
- [ ] T117 [US8] Implement intervention queue manager in `backend/src/services/rpa/queue_manager.py` (create, update, resolve interventions)
- [ ] T118 [US8] Create Pydantic schemas for RPA interventions in `backend/src/api/schemas/rpa.py`
- [ ] T119 [US8] Implement RPA intervention routes in `backend/src/api/routes/rpa_interventions.py` (queue listing, resolution endpoints)

**Frontend UI**:
- [ ] T120 [US8] Create RPAInterventionQueue component in `frontend/src/components/RPAInterventionQueue.tsx` (operator dashboard with priority sorting)
- [ ] T121 [US8] Create ResolutionModal component in `frontend/src/components/ResolutionModal.tsx` (operator input form for 2FA/CAPTCHA)

**Checkpoint**: RPA intervention queue complete with priority-based operator workflow

---

## Phase 11: Polish & Cross-Cutting Concerns

**Purpose**: Improvements that affect multiple user stories

- [ ] T122 [P] Add comprehensive logging across all services (structured JSON logs per constitution Section VI)
- [ ] T123 [P] Add performance monitoring instrumentation (response time tracking for <200ms p95 target)
- [ ] T124 [P] Add rate limiting to all API endpoints (prevent abuse, FR-028 monitoring)
- [ ] T125 [P] Add Prometheus metrics export endpoints in `backend/src/api/routes/metrics.py`
- [ ] T126 [P] Create quickstart validation script in `backend/scripts/validate_quickstart.sh` (run all setup steps from quickstart.md)
- [ ] T127 [P] Add unit tests for business logic in `backend/tests/unit/`:
  - test_deduplication.py (md5 composite hash logic per FR-002)
  - test_priority_scoring.py (FR-030 exponential urgency formula)
  - test_match_rate.py (FR-033 time-window calculation)
- [ ] T128 [P] Add E2E Playwright tests for critical user journeys in `frontend/tests/e2e/`
- [ ] T129 [P] Update API documentation with final endpoint changes in `docs/06-delivery/api/openapi-spec.yaml`
- [ ] T130 [P] Security hardening: input validation, SQL injection prevention, XSS protection
- [ ] T131 [P] Code cleanup and refactoring across all services
- [ ] T132 [P] Performance optimization: query optimization, caching strategies, connection pooling
- [ ] T133 [P] Implement budget anomaly detector in `backend/src/services/analytics/budget_anomaly.py` (FR-034: flag opportunities outside 2σ from category mean with INFO/WARNING/CRITICAL severity tiers)
- [ ] T134 [P] Implement ML recommender placeholder in `backend/src/services/ml/recommender.py` (FR-035: confidence threshold ≥0.7 with Suggested/Recommended/Highly Recommended tiers)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies - can start immediately
- **Foundational (Phase 2)**: Depends on Setup completion - BLOCKS all user stories
- **User Stories (Phases 3-8)**: All depend on Foundational phase completion
  - US1, US2, US3 can proceed in parallel (if staffed) - all are P1 priority
  - US4, US5 can start after US2 completes (subscription management dependencies)
  - US6 can start after US1 and US5 complete (requires opportunities and dashboard)
- **Platform Monitoring (Phase 9)**: Can run in parallel with user stories after Foundational
- **RPA Queue (Phase 10)**: Can run in parallel with user stories after Foundational
- **Polish (Phase 11)**: Depends on all desired user stories being complete

### User Story Dependencies

- **User Story 1 (P1)**: Can start after Foundational (Phase 2) - No dependencies on other stories
- **User Story 2 (P1)**: Can start after Foundational (Phase 2) - Independent of US1 but integrates with it
- **User Story 3 (P1)**: Depends on US2 completion (requires subscriptions and matches to notify)
- **User Story 4 (P2)**: Depends on US2 completion (extends subscription management)
- **User Story 5 (P2)**: Can start after Foundational (Phase 2) - Uses US1 opportunities but independently testable
- **User Story 6 (P3)**: Depends on US1 (requires opportunities) and US5 (conversion UI in dashboard)

### Within Each User Story

- Contract tests MUST be written and FAIL before implementation
- Integration tests MUST be written and FAIL before implementation
- Models before services
- Services before API routes
- Backend implementation before frontend components
- Story complete before moving to next priority

### Parallel Opportunities

- **Setup Phase**: All tasks marked [P] can run in parallel (T003-T006)
- **Foundational Phase**: All tasks marked [P] can run in parallel (T008-T017)
- **Within User Stories**: All tasks marked [P] can run in parallel
  - Example US1 models: T024-T025 parallel
  - Example US1 adapters: T027-T030 parallel
  - Example US2 models: T043-T044 parallel
  - Example US5 frontend: T085-T087 parallel
- **Across User Stories**: US1, US2, US5 can start in parallel after Foundational completes (if team capacity allows)
- **Polish Phase**: Most tasks are independent and can run in parallel (T122-T132)

---

## Parallel Example: User Story 1

```bash
# Launch all contract tests for User Story 1 together:
Task: "Contract test for CCGP adapter" (T018)
Task: "Contract test for Shanghai adapter" (T019)
Task: "Contract test for Guangdong adapter" (T020)
Task: "Contract test for Beijing adapter" (T021)

# Launch all models for User Story 1 together:
Task: "Create Opportunity model" (T024)
Task: "Create PlatformPollState model" (T025)

# Launch all platform adapters for User Story 1 together:
Task: "Implement CCGP adapter" (T027)
Task: "Implement Shanghai adapter" (T028)
Task: "Implement Guangdong adapter" (T029)
Task: "Implement Beijing adapter" (T030)
```

---

## Parallel Example: User Story 2

```bash
# Launch all models for User Story 2 together:
Task: "Create Subscription model" (T043)
Task: "Create SubscriptionMatch model" (T044)

# Launch backend schema and frontend components in parallel:
Task: "Create subscription Pydantic schemas" (T045)
Task: "Create SubscriptionForm component" (T052)
Task: "Create SubscriptionList component" (T053)
```

---

## Implementation Strategy

### MVP First (User Stories 1, 2, 3 Only - Complete P1 Priority)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational (CRITICAL - blocks all stories)
3. Complete Phase 3: User Story 1 (Opportunity Discovery)
4. Complete Phase 4: User Story 2 (Subscriptions)
5. Complete Phase 5: User Story 3 (Notifications)
6. **STOP and VALIDATE**: Test full discovery → matching → notification flow
7. Deploy/demo if ready

This delivers the core value proposition: automated opportunity discovery with filtered notifications.

### Incremental Delivery (Add P2 and P3 Stories)

1. Complete Setup + Foundational → Foundation ready
2. Add User Story 1 → Test independently → Checkpoint
3. Add User Story 2 → Test independently → Checkpoint
4. Add User Story 3 → Test E2E flow → Deploy/Demo (MVP!)
5. Add User Story 4 → Test lifecycle management → Deploy/Demo
6. Add User Story 5 → Test dashboard browsing → Deploy/Demo
7. Add User Story 6 → Test conversion workflow → Deploy/Demo
8. Add Platform Monitoring (Phase 9) → Deploy/Demo
9. Add RPA Queue (Phase 10) → Deploy/Demo
10. Polish (Phase 11) → Final production deployment

Each story adds value without breaking previous stories.

### Parallel Team Strategy

With multiple developers:

1. **Team completes Setup + Foundational together** (Phases 1-2)
2. **Once Foundational is done**:
   - Developer A: User Story 1 (Aggregation)
   - Developer B: User Story 2 (Subscriptions)
   - Developer C: User Story 5 (Dashboard)
3. **After US1 + US2 complete**:
   - Developer A: User Story 3 (Notifications)
   - Developer B: User Story 4 (Subscription Lifecycle)
   - Developer C: Platform Monitoring (Phase 9)
4. **Final integration**:
   - Developer A: User Story 6 (Conversion)
   - Developer B+C: RPA Queue (Phase 10)
   - All developers: Polish (Phase 11)

Stories complete and integrate independently.

---

## Notes

- [P] tasks = different files, no dependencies
- [Story] label maps task to specific user story for traceability (US1-US8)
- Each user story should be independently completable and testable
- **Contract tests first**: Verify tests fail before implementing
- **TDD discipline**: Write test → ensure failure → implement → ensure pass
- Commit after each task or logical group
- Stop at any checkpoint to validate story independently
- Avoid: vague tasks, same file conflicts, cross-story dependencies that break independence
- **Total task count**: 134 tasks
  - Setup: 6 tasks
  - Foundational: 11 tasks (blocking)
  - User Story 1 (P1): 21 tasks
  - User Story 2 (P1): 17 tasks
  - User Story 3 (P1): 14 tasks
  - User Story 4 (P2): 6 tasks
  - User Story 5 (P2): 16 tasks
  - User Story 6 (P3): 10 tasks
  - Platform Monitoring: 14 tasks
  - RPA Queue: 7 tasks
  - Polish: 12 tasks

**Parallel opportunities**: ~60% of tasks marked [P] for parallel execution within phases
