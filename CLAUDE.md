# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a **bid workflow management system (投标全流程管理系统)** for automating and streamlining the end-to-end bidding process from opportunity discovery through submission and archival. The system aims to reduce cycle time by ≥20%, improve coverage to ≥95%, and reduce rework by ≥30%.

**Core Value Proposition**: Digitize the "screening → registration → preparation → decision → production → review → submission → opening → archival" workflow with full traceability and measurability.

## System Architecture

### Technology Stack (MVP Target)

**Backend Stack** (from `docs/03-architecture/technology-decisions.md`):
- **Language**: Python 3.10+
- **Web Framework**: FastAPI (async support, auto-generated OpenAPI docs, type safety)
- **ORM**: SQLAlchemy 2.0 with asyncpg driver
- **Database**: PostgreSQL 14+ (JSONB for metadata, full-text search)
- **Workflow Engine**: APScheduler (cron-based opportunity aggregation)
- **Background Jobs**: Celery with Redis broker (async document generation)
- **Cache & Session**: Redis 7+
- **Object Storage**: MinIO (dev) / S3 (production) for documents and attachments

**Frontend Stack**:
- **Framework**: React 18+ with TypeScript 5+
- **State Management**: Redux Toolkit
- **UI Components**: Ant Design 5+
- **Calendar**: FullCalendar 6+ (Kanban + Timeline views)
- **Real-time Collaboration**: Yjs (CRDT) + Socket.io + PostgreSQL persistence
- **Build Tool**: Vite 5+
- **Testing**: Vitest (unit) + Playwright (E2E)

**Document Processing**:
- **DOCX Templates**: docxtpl (python-docx-template library with Jinja2 syntax)
- **PDF Generation**: WeasyPrint (HTML → PDF) or docx → PDF conversion
- **PDF Parsing**: pdfplumber for deadline extraction
- **Date Parsing**: dateparser + custom Chinese regex (primary), transformers (shibing624/bert4ner-base-chinese) for ML fallback

**RPA & Automation**:
- **RPA Framework**: Playwright (modern, reliable, multi-browser support)
- **Secrets Management**: HashiCorp Vault (dev) / AWS Secrets Manager (production)
- **2FA Handling**: Stateful pause MVP with Redis + human-in-loop (per `docs/03-architecture/technology-decisions.md` Decision 5)
- **Session Management**: Encrypted storage_state per platform with expiration validation

**Notifications** (from `docs/03-architecture/technology-decisions.md` Decision 1):
- **Email**: Alibaba Cloud DirectMail (阿里云邮件推送) - ¥10-20/month for MVP
- **IM Platform**: DingTalk (钉钉) API - primary enterprise notification channel
- **Calendar**: DingTalk/WeChat Work native Calendar APIs with webhook confirmation
- **Delivery Tracking**: Webhook callbacks for audit trail (FR-034)

**Infrastructure**:
- **API Gateway**: Nginx (reverse proxy, rate limiting, static file serving)
- **Monitoring**: Prometheus + Grafana (metrics, SLA tracking)
- **Logging**: Structured JSON logs (per `engineering-constitution.md` Section VI)
- **Error Tracking**: Sentry (optional, for production)
- **Container Orchestration**: Docker Compose (dev) / Kubernetes (production)

### Service Boundaries

The system is organized into these logical service domains:

1. **Opportunity Management** (机会管理): Opportunity tracking, subscriptions, aggregation, deduplication
2. **Document & Templates** (文档与模板): Template library, variables, generation, consistency validation
3. **Budget & Costing** (预算与成本): Cost items, versions, strategies, import/export
4. **Approval & Review** (审批与评审): Task assignment, annotations, gate rules, SLA tracking
5. **Submission & Receipt** (提交与回执): RPA/e-bidding, receipt validation, archival
6. **Compliance & Audit** (合规与审计): RBAC, audit trails, privacy, watermarking
7. **Notification Center** (通知中心): IM/email notifications, calendar invites, escalations

### Data Model (Core Tables)

Key entities defined in `docs/03-architecture/data-model/entities.md` (schema: `schema.sql`):

- `tender`: Source, title, budget, deadline, status
- `requirement`: Type, scoring criteria linked to tender
- `decision`: Go/no-go verdict, score, risks
- `budget`: Versioned budget with totals and margins
- `document`: Type, path, version tracking
- `submission`: Submission channel, receipt numbers, status
- `audit_log`: Actor, action, target, timestamp

### Platform Integration Strategy

Priority platforms (P0/P1) defined in `docs/03-architecture/integration/platforms.md`:

- **P0**: China Government Procurement Network (中国政府采购网), Shanghai ZFCG, Guangdong ZFCG
- **P1**: Beijing GGZY, E-guarantee bonds/bank direct connection

Integration approach: Official APIs > Web scraping > RPA automation (always compliance-first per `docs/04-security-compliance/scraping_policy.md`)

## Key Workflows & SLAs

Defined in `docs/02-process/sla_raci.md`:

- **Screening** (筛查): 24h SLA - RPA/crawler responsible, bid manager accountable
- **Registration** (报名购标): 24h SLA - RPA/procurement responsible
- **Preparation** (准备与清单): 48h SLA - Bid manager responsible
- **Decision** (成本会决策): 24h SLA - Management responsible
- **Documentation** (文档): T-3d before deadline - Technical/bid manager responsible
- **Review** (审核): 48h SLA - Reviewers responsible, blocking issues escalate
- **Submission** (提交): T-1d before deadline - RPA/bid manager responsible
- **Archival** (归档): 24h post-opening - Bid manager responsible

## RBAC Model

Roles defined in `docs/04-security-compliance/rbac.md`:

- **Admin**: Full system access
- **BidManager**: Project management and orchestration
- **Reviewer**: Tech/Legal/Finance reviewers with domain-specific permissions
- **RPAOps**: RPA/automation operations
- **Viewer**: Read-only access

Resources: Tender, Document, Budget, Submission, Decision, Settings

Security principles: Least privilege, project-level and section-level access, watermarking for sensitive exports

## Development Guidelines

> **Formal Principles**: See `docs/07-project/engineering-constitution.md` for the project's official governance standards (test-first development, code quality, UX consistency, performance & SLA compliance, security & compliance, observability). This section provides quick-reference guidance for day-to-day development.

See `docs/06-delivery/dev-ops/quickstart.md` for local development environment setup.

### Testing Strategy

Per `docs/06-delivery/testing/strategy.md`:

- **Unit Tests**: Data models and validation rules
- **Integration Tests**: Document generation, budget import/export, gate rules
- **E2E Tests**: RPA submission flows (sandbox platforms)
- **Compliance Tests**: Sensitive word filtering, privacy masking, permission regression

### API Standards

Per `docs/06-delivery/api/api-guidelines.md`:

- **Versioning**: URL prefix or header-based, backward compatibility priority
- **Idempotency**: Write operations with idempotency keys
- **Error Codes**: Layered 4xx/5xx responses
- **Pagination**: `limit/offset` or `cursor`-based with unified list response structure

See `docs/06-delivery/api/openapi-spec.yaml` for the full API contract.

### RPA Automation Standards

RPA playbooks in `docs/05-automation/rpa/platform_playbooks/`:

- **Structure**: Login → Registration/Clarification → Purchase/Download → Upload → Receipt
- **Logging**: Screenshot naming: `<platform>/<step>_<YYYYMMDD-HHMMSS>_<status>.png`
- **Attachments**: `<bidId>/<phase>/<originalName>.<ext>` with platform hash preservation
- **Compliance**: Must follow `docs/04-security-compliance/scraping_policy.md` - never bypass security controls

### AI Integration

Per `docs/05-automation/ai/prompts.md`:

- **Notice Parsing**: Extract structured fields + gap analysis (rule-based fallback)
- **Draft Generation**: Outline → module assembly → variable substitution (with sensitive word filtering)
- **Clarification Drafts**: Issue identification → clause citation → suggested wording (always human-reviewed)

## Documentation Structure

All documentation is in `docs/` organized by category:

- `01-product/`: Vision, personas, use cases, KPIs
- `02-process/`: Workflows, SLA/RACI, operational playbooks, calendars
- `03-architecture/`: System architecture, service boundaries, data models, integration
- `04-security-compliance/`: RBAC, audit logging, privacy, compliance policies
- `05-automation/`: Crawler specs, RPA playbooks, AI prompts, document templates
- `06-delivery/`: API guidelines, frontend UX, dev/ops guides, testing, releases
- `07-project/`: Roadmap, MVP scope, risks, communication

**Documentation Standards** (from `docs/README.md`):
- Use PR workflow with at least 1 owner review for documentation changes
- Diagrams (BPMN/PlantUML) must pass syntax validation
- Links must be valid and reachable
- Version updates go in `06-delivery/release-notes/CHANGELOG.md`

## MVP Scope

Per `docs/01-product/vision.md` and `docs/07-project/mvp-scope.md`:

**In Scope**:
- Opportunity dashboard and subscriptions (2-3 platforms, keyword/region filtering)
- Basic state machine with calendar reminders (clarification/opening/deposit milestones)
- Template library with one-click draft generation
- Lightweight budget model (Excel import/export, version comparison)
- Parallel review with annotations and gate rules
- E-bidding RPA pilot with receipt validation

**Out of Scope**:
- Full platform coverage
- Complex encryption compatibility
- Advanced pricing algorithms
- Full intelligent writing
- Automatic win probability prediction

See `docs/07-project/implementation-plan.md` for the detailed stage breakdown and constitution compliance validation.

## Success Metrics (First 3 Months)

From `docs/01-product/vision.md`:

- **Cycle Time**: End-to-end time reduced by ≥20% per person
- **Quality**: Clause coverage ≥95%, fatal defect rate <1%
- **Efficiency**: Automation success rate ≥80%, rework rate reduced by ≥30%
- **Effectiveness**: Win rate improvement measurable (by industry/region vs. baseline)

## Important Constraints

1. **Compliance First**: Always follow `docs/04-security-compliance/scraping_policy.md` - never bypass platform security or rate limits
2. **Human in Loop**: AI-generated content (clarifications, drafts) must always have human review gates
3. **Audit Trails**: All actions must be logged to `audit_log` with actor, action, target, timestamp
4. **SLA Adherence**: Respect defined SLAs - implement escalation paths when blocking issues arise
5. **Least Privilege**: Follow RBAC model strictly - project-level and section-level access controls
