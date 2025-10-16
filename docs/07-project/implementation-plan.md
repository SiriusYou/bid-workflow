# Implementation Plan: Intelligent Bid Workflow Hub

**Feature**: 001-build-a-system
**Created**: 2025-10-09
**Status**: In Planning → Ready for Implementation

## Purpose

This document provides the implementation roadmap for the Intelligent Bid Workflow Hub system, including technology stack summary, constitution compliance validation, implementation stages, and complexity tracking.

**Related Documentation**:
- Feature Specification: `/specs/001-build-a-system/spec.md` (39 FRs, user stories)
- Technology Decisions: `docs/03-architecture/technology-decisions.md` (5 research decisions)
- Data Model: `docs/03-architecture/data-model/entities.md` (11 entities)
- API Contracts: `docs/06-delivery/api/openapi-spec.yaml` (20+ REST endpoints)
- Quickstart Guide: `docs/06-delivery/dev-ops/quickstart.md` (local development setup)

---

## Technology Stack Summary

Based on research findings documented in `docs/03-architecture/technology-decisions.md`:

**Frontend Stack**:
- Framework: React 18+ with TypeScript
- State Management: Redux Toolkit
- UI Components: Ant Design (WCAG 2.1 AA compliant)
- Calendar: FullCalendar + react-big-calendar (Kanban + Timeline views)
- Real-time Collaboration: Yjs (CRDT) + Socket.io
- Build Tool: Vite 5+
- Testing: Vitest (unit) + Playwright (E2E)

**Backend Stack**:
- Language: Python 3.10+
- Web Framework: FastAPI (async support, OpenAPI auto-generation)
- ORM: SQLAlchemy 2.0 with asyncpg driver
- Database: PostgreSQL 14+ (JSONB, full-text search)
- Workflow Engine: APScheduler (cron-based opportunity aggregation)
- Background Jobs: Celery with Redis broker
- Cache & Session: Redis 7+
- Object Storage: MinIO (dev) / S3 (production)

**Document Processing**:
- DOCX Templates: docxtpl (python-docx-template with Jinja2 syntax)
- PDF Generation: WeasyPrint (HTML → PDF)
- PDF Parsing: pdfplumber (deadline extraction)
- Date Parsing: dateparser + custom Chinese regex (primary), HuggingFace BERT NER (ML fallback)

**RPA & Automation**:
- RPA Framework: Playwright (modern, reliable, multi-browser support)
- Secrets Management: HashiCorp Vault (dev) / AWS Secrets Manager (production)
- 2FA Handling: Stateful pause MVP with Redis + human-in-loop
- Session Management: Encrypted storage_state per platform

**Notifications** (see `docs/03-architecture/technology-decisions.md` Decision 1):
- Email: Alibaba Cloud DirectMail (阿里云邮件推送)
- IM Platform: DingTalk (钉钉) API
- Calendar: DingTalk/WeChat Work native Calendar APIs
- Delivery Tracking: Webhook callbacks for audit trail

**Infrastructure**:
- API Gateway: Nginx (reverse proxy, rate limiting)
- Monitoring: Prometheus + Grafana (SLA tracking)
- Logging: Structured JSON logs
- Error Tracking: Sentry (optional, production)
- Container Orchestration: Docker Compose (dev) / Kubernetes (production)

---

## Engineering Constitution Compliance

### Initial Compliance Check (Planning Phase)

**Evaluated**: All 6 principles validated during planning phase

| Principle | Status | Key Evidence |
|-----------|--------|--------------|
| **I. Test-First Development** | ✅ PASS | pytest + pytest-asyncio (backend), Vitest + Playwright (frontend), OpenAPI contract testing |
| **II. Code Quality** | ✅ PASS | Single Responsibility design, Black + mypy + ruff (backend), ESLint + Prettier (frontend) |
| **III. UX Consistency** | ✅ PASS | Ant Design component library, consistent error responses, multi-channel notifications |
| **IV. Performance & SLA** | ✅ PASS | FastAPI async, <30s doc generation, <500ms API response, Prometheus monitoring |
| **V. Security & Compliance** | ✅ PASS | Secrets Manager, JWT auth, RBAC, audit logging, human-in-loop for RPA 2FA |
| **VI. Observability** | ✅ PASS | JSON logs, Prometheus metrics, audit_log table (7-year retention), SLA dashboards |

### Post-Design Compliance Re-evaluation

**Evaluated After**: Phase 0 (docs/03-architecture/technology-decisions.md) and Phase 1 (docs/03-architecture/data-model/entities.md, docs/06-delivery/api/openapi-spec.yaml, docs/06-delivery/dev-ops/quickstart.md) completion

**Result**: ✅ All 6 Principles PASS

**Key Validation Points**:

1. **Test-First Development**:
   - Backend: pytest + pytest-asyncio with async FastAPI support
   - Frontend: Vitest (unit) + Playwright (E2E)
   - Contract: OpenAPI validation (spec-driven testing)
   - Coverage targets: Core logic ≥80%, Security-critical paths 100%

2. **Code Quality Standards**:
   - All 5 technical unknowns resolved with data-driven decisions
   - Single Responsibility evident in 11 focused entities
   - Clear separation of concerns with 20+ API endpoints organized by functional area

3. **UX Consistency**:
   - Consistent error response structure (400/401/404/422/500)
   - Async document generation pattern (202 Accepted → task_id polling)
   - Multi-channel notification strategy (email, IM, calendar)

4. **Performance & SLA Compliance**:
   - docxtpl achieves <30s for 50-page documents (meets FR-019)
   - dateparser + regex ~10ms for 80% of documents (50x faster than 500ms target)
   - Yjs CRDT merge <100ms (5x faster than 500ms target)
   - Environment variables for performance tuning (timeouts configurable)

5. **Security & Compliance First**:
   - Secrets Manager (HashiCorp Vault / AWS Secrets Manager) for RPA credentials
   - Stateful pause MVP ensures human-in-loop for 2FA
   - Bearer JWT authentication on all endpoints
   - RBAC integration with 5 roles (Admin, BidManager, Reviewer, RPAOps, Viewer)
   - AuditLogEntry captures all actions with actor, target, timestamp

6. **Observability & Audit Trails**:
   - AuditLogEntry entity with comprehensive fields (indexed for efficient queries)
   - Structured JSON logging with LOG_LEVEL and LOG_FORMAT configuration
   - All write operations logged via middleware
   - Notification delivery webhooks provide audit trail

**Recommendations for Implementation**:
1. Add WebSocket authentication validation tests (JWT token in connection handshake)
2. Implement Yjs collaboration event logging to AuditLogEntry
3. Add RPA lifecycle audit logging (pause/resume events)
4. Create Prometheus dashboards for performance metrics (doc generation, deadline extraction, WebSocket latency)

**Constitution Violations**: None identified. All principles satisfied with concrete implementation guidance.

---

## Service Boundaries (MVP Scope)

Per Engineering Constitution Section "Service Boundaries", this feature spans **4 primary service domains**:

### 1. Opportunity Management (P1)
- Aggregation from 3 platforms (CCGP, Shanghai ZFCG, Guangdong ZFCG)
- Subscription filters (keywords, regions, budget ranges)
- Real-time alerts (4-hour SLA) + daily digest emails (8:00 AM)
- Dashboard with search/filter capabilities

### 2. Calendar & Tracking (P1)
- Kanban board with drag-drop status updates
- Deadline extraction from tender documents (hybrid regex + ML)
- Automated reminders (T-2d, T-1d, T-4h)
- Calendar export (iCal format)

### 3. Document & Templates (P2)
- Template library with categorization
- Variable substitution + modular content blocks (docxtpl)
- DOCX/PDF generation (<30s for 50-page docs)
- Document version history

### 4. Approval & Review (P2)
- Parallel review workflows (5+ concurrent reviewers)
- Document annotation tools (inline comments, highlights via Yjs)
- Mandatory approval gates (blocking submission)
- Audit trail (who, when, what, outcome)

**Out of Scope for MVP** (deferred to post-MVP):
- Budget & Costing service (Excel import/export)
- Submission & Receipt service (RPA pilot limited)
- Full RPA automation (manual fallback for complex flows)

---

## Implementation Stages

### Stage 1: Opportunity Aggregation & Subscription (P1)

**Goal**: Enable users to discover and subscribe to tender opportunities with automated notifications.

**Timeline**: Week 1-3 (3 weeks)

**Success Criteria**:
- Users can create subscriptions with keyword/region/budget filters
- System aggregates opportunities from 3 platforms daily
- Matching opportunities trigger notifications within 4 hours
- Daily digest emails sent at 8:00 AM

**Key Tasks**:
1. Database schema migration (Opportunity, Subscription, Subscription Match entities)
2. Platform aggregation workers (3 platforms: CCGP, Shanghai, Guangdong)
3. Deduplication logic (title + agency + date hash)
4. Subscription matching engine (keyword/region/budget scoring)
5. Notification delivery integration (DirectMail + DingTalk)
6. Opportunity dashboard UI (React + Ant Design table/filters)
7. Subscription management UI (CRUD operations)

**Tests**:
- Unit: Deduplication logic, match scoring algorithm
- Integration: Platform aggregation end-to-end, notification delivery
- E2E: User creates subscription → opportunity matches → notification received

### Stage 2: Kanban Board & Deadline Tracking (P1)

**Goal**: Visual project tracking with automated deadline reminders.

**Timeline**: Week 4-5 (2 weeks)

**Success Criteria**:
- Projects displayed on Kanban board with status columns
- Deadline extraction from uploaded tender documents (95% accuracy)
- Reminder notifications sent at T-2d, T-1d, T-4h
- Projects visually color-coded by urgency (red <24h, yellow <72h, green >72h)

**Key Tasks**:
1. Database schema migration (Bid Project entity)
2. Deadline extraction service (dateparser + regex, BERT NER fallback)
3. Manual date confirmation UI (for confidence <0.85)
4. Kanban board UI (FullCalendar library, drag-drop)
5. Reminder scheduling (Celery Beat tasks)
6. Calendar export API (iCal format)

**Tests**:
- Unit: Deadline extraction accuracy (Chinese date formats)
- Integration: Reminder scheduling triggers at correct times
- E2E: User uploads document → deadlines extracted → reminders sent

### Stage 3: Document Generation Engine (P2)

**Goal**: Generate bid proposal documents from templates with auto-populated variables.

**Timeline**: Week 6-7 (2 weeks)

**Success Criteria**:
- Users can select template + modules + variables
- Document generation completes in <30s for 50-page documents
- Generated documents available for download (DOCX/PDF)
- Version history tracked for all documents

**Key Tasks**:
1. Database schema migration (Document Template, Generated Document entities)
2. docxtpl integration (template engine setup)
3. Celery async document generation worker
4. Template library UI (browse, preview variables/modules)
5. Document generation form UI (variable inputs, module selection)
6. Document preview/download API
7. Version history tracking

**Tests**:
- Unit: Template rendering with variables
- Integration: Full document generation pipeline (template → DOCX → S3 upload)
- Performance: 50-page document generation <30s SLA

### Stage 4: Review Workflows & Approval Gates (P2)

**Goal**: Parallel review with real-time collaboration and mandatory approval gates.

**Timeline**: Week 8-9 (2 weeks)

**Success Criteria**:
- Multiple reviewers can annotate document simultaneously
- Annotations sync in real-time (<500ms latency)
- Mandatory gates block submission until approved
- Complete audit trail of all review activity

**Key Tasks**:
1. Database schema migration (Review Task, Review Comment entities)
2. Yjs + Socket.io WebSocket server setup
3. PostgreSQL persistence for Yjs CRDT state
4. Annotation UI (inline comments, highlights, section feedback)
5. Review assignment workflow (assigner → reviewers + deadlines)
6. Approval gate enforcement (submission button disabled until gates cleared)
7. Audit logging for all review events

**Tests**:
- Unit: Approval gate state machine logic
- Integration: Yjs CRDT conflict resolution, annotation persistence
- E2E: User assigns reviewers → annotations added → approvals granted → document submittable

### Stage 5: Integration & E2E Testing

**Goal**: End-to-end validation of complete workflows.

**Timeline**: Week 10 (1 week)

**Success Criteria**:
- All user stories pass acceptance tests
- Performance SLAs validated under load
- Security regression tests pass (RBAC, audit logging)
- Documentation complete (API docs, developer guides)

**Key Tasks**:
1. E2E test suite completion (Playwright workflows)
2. Load testing (Locust or k6, 100 concurrent users)
3. Security audit (OWASP Top 10 checks)
4. API documentation review (OpenAPI spec accuracy)
5. Developer onboarding validation (quickstart guide accuracy)
6. Bug fixing and polish

**Tests**:
- E2E: Complete workflow from opportunity discovery → document generation → review → submission
- Load: API response times <500ms p95 under 100 concurrent users
- Security: RBAC permission enforcement, audit log completeness

---

## Complexity Tracking

### Identified Complexities

1. **Real-time Collaboration (Yjs + Socket.io)**
   - **Challenge**: Concurrent document annotations require conflict resolution
   - **Mitigation**: CRDT (Yjs) provides auto-resolving conflicts, PostgreSQL persistence for state recovery
   - **Risk Level**: Medium
   - **Status**: Mitigated via technology decision (see `docs/03-architecture/technology-decisions.md` Decision 4)

2. **RPA Authentication (2FA/CA Handling)**
   - **Challenge**: Platform-specific 2FA/CA handling adds variability to automation flows
   - **Mitigation**: Stateful pause pattern with human-in-loop, explicit automation boundaries
   - **Risk Level**: Medium
   - **Status**: Mitigated via technology decision (see `docs/03-architecture/technology-decisions.md` Decision 5)

3. **Deadline Extraction (Ambiguous Date Formats)**
   - **Challenge**: Ambiguous date formats in tender documents require robust parsing + manual review fallback
   - **Mitigation**: Hybrid approach (regex 80%, ML 15%, manual review 5%), confidence threshold <0.85 triggers manual review
   - **Risk Level**: Low
   - **Status**: Mitigated via technology decision (see `docs/03-architecture/technology-decisions.md` Decision 3)

4. **Multi-Platform Aggregation (Platform Variability)**
   - **Challenge**: Each platform has unique structure, auth, rate limits
   - **Mitigation**: Platform adapters with unified interface, individual playbooks per platform
   - **Risk Level**: Low
   - **Status**: Mitigated via platform playbook approach (see `docs/05-automation/rpa/platform_playbooks/`)

### Mitigation Strategies

1. **Technology Selection**: All technologies selected based on data-driven research with alternatives evaluated
2. **Human-in-Loop**: AI/RPA outputs require manual confirmation for edge cases (constitution requirement)
3. **Incremental Implementation**: Stages 1-5 allow for learning and adaptation
4. **Test-First Approach**: Unit/integration/E2E tests written before implementation (constitution requirement)
5. **Performance Monitoring**: Prometheus metrics track SLA compliance in real-time

---

## Dependencies

### External Platform Integration
- China Government Procurement Network (CCGP) API/scraping patterns
- Shanghai ZFCG, Guangdong ZFCG platform access (authentication, rate limits)
- Platform compliance policies per `docs/04-security-compliance/scraping_policy.md`

### Third-Party Services
- Alibaba Cloud DirectMail (email delivery)
- DingTalk / WeChat Work APIs (IM notifications, calendar integration)
- MinIO or S3-compatible storage (object storage credentials)
- HashiCorp Vault or AWS Secrets Manager (RPA credential storage)

### Development Tools
- PostgreSQL 14+ database server
- Redis 7+ server (Celery broker + cache)
- Docker & docker-compose (local environment parity)
- Playwright browsers (Chromium, Firefox for RPA testing)

---

## Open Questions for Client Validation

1. **IM Platform**: Already using DingTalk or WeChat Work? (Impacts notification + calendar integration choice)
2. **Email Domain**: Which domain for notifications? (Requires DNS access for SPF/DKIM setup)
3. **Secrets Manager**: Prefer HashiCorp Vault (self-hosted) or AWS Secrets Manager (managed)?
4. **GPU Availability**: GPU access for ML deadline extraction? (CPU sufficient for MVP, GPU nice-to-have for scale)
5. **User Directory**: LDAP/AD integration available? (Impacts IM user mapping: auto vs. manual)

---

## Next Steps

**Current Status**: ✅ Planning Complete

**Ready to Begin**: Stage 1 - Opportunity Aggregation & Subscription

**Kickoff Checklist**:
- [ ] Review this implementation plan with team
- [ ] Set up development environment using `docs/06-delivery/dev-ops/quickstart.md`
- [ ] Create Stage 1 feature branch
- [ ] Initialize database with Phase 1 migrations (Opportunity, Subscription, Notification entities)
- [ ] Begin Stage 1 Task 1: Database schema migration

**Tracking**:
- Implementation progress tracked in project management tool (link TBD)
- Weekly progress reviews against stage success criteria
- Constitution compliance validated at each stage completion

---

**Last Updated**: 2025-10-09
**Status**: Ready for Implementation
**Owner**: Development Team Lead
