<!--
  ============================================================================
  SYNC IMPACT REPORT
  ============================================================================

  Version Change: [TEMPLATE] → 1.0.0

  Principles Added:
  - I. Test-First Development (NON-NEGOTIABLE)
  - II. Code Quality Standards
  - III. User Experience Consistency
  - IV. Performance & SLA Compliance
  - V. Security & Compliance First
  - VI. Observability & Audit Trails

  Sections Added:
  - Technical Standards (service boundaries, database standards, API design)
  - Development Workflow (planning, implementation flow, quality gates)

  Templates Requiring Updates:
  - ✅ .specify/templates/plan-template.md: Constitution Check section references added principles
  - ✅ .specify/templates/spec-template.md: No constitution-specific dependencies
  - ✅ .specify/templates/tasks-template.md: Task categorization aligns with testing discipline

  Follow-up TODOs: None

  Notes: Ported from comprehensive engineering constitution at
  docs/07-project/engineering-constitution.md (Version 1.0.0, Ratified 2025-10-08)
  ============================================================================
-->

# Bid Workflow Management System Constitution

## Core Principles

### I. Test-First Development (NON-NEGOTIABLE)

**MANDATORY for all features**: Tests MUST be written BEFORE implementation and MUST fail before
code is written to make them pass.

- Red-Green-Refactor cycle is strictly enforced
- Test categories by priority:
  - **Contract tests**: API endpoints, RPA platform interfaces (MANDATORY for integration points)
  - **Integration tests**: Document generation, budget import/export, gate rules, workflow state
    transitions
  - **Unit tests**: Data models, validation rules, business logic
  - **E2E tests**: RPA submission flows (sandbox platforms), end-to-end user journeys
  - **Compliance tests**: Sensitive word filtering, privacy masking, RBAC permission regression
- All tests MUST be independently runnable and deterministic
- Coverage targets: ≥80% for core business logic, 100% for security-critical paths

**Rationale**: The system handles compliance-critical bid submissions with strict SLAs (24-48h).
Defects can result in missed deadlines, legal non-compliance, or financial losses. Test-first
development ensures correctness before production and enables confident refactoring.

### II. Code Quality Standards

Code MUST prioritize clarity, maintainability, and consistency over cleverness.

- **Single Responsibility**: Each function/class does ONE thing well
- **Boring is Better**: Choose obvious solutions over clever abstractions
- **Clear Intent**: Code should read like documentation; if explanation needed, refactor
- **Incremental Progress**: Small commits that compile and pass tests (NEVER commit broken code)
- **No Premature Optimization**: Optimize only with profiling data proving the need
- **Learning from Existing Patterns**: Study codebase before implementing; match existing
  conventions
- **Linting & Formatting**: All code MUST pass project linters before commit (hooks enforced)
- **Maximum 3 Attempts Rule**: After 3 failed attempts, STOP and reassess approach (document
  failures, research alternatives, question fundamentals)

**Rationale**: This system will be maintained by multiple teams across bid management, legal,
finance, and RPA operations. Code clarity directly impacts incident response speed and feature
velocity.

### III. User Experience Consistency

All user-facing features MUST provide consistent, predictable interactions aligned with user
workflows.

- **Dashboard First**: Opportunity tracking, calendar views, and inbox are primary interaction
  models
- **SLA Visibility**: Users MUST always see time remaining and escalation status
- **Approval Flows**: Annotations, gate rules, and blocking issues use unified UI patterns
- **Error Messaging**: Errors MUST be actionable (what failed, why, next steps) with severity
  levels
- **Responsive Design**: Desktop-first (bid managers), mobile-aware (approvers on-the-go)
- **Accessibility**: WCAG 2.1 AA minimum for all interactive elements
- **Notification Consistency**: IM/email/calendar invites follow unified templates with clear CTAs
- **Language Support**: Bilingual (Chinese/English) with consistent terminology mapping

**Rationale**: The system serves 4+ persona types (BidManager, Reviewer, RPAOps, Admin) with
different skill levels and contexts. Consistency reduces training overhead and user errors during
time-critical workflows.

### IV. Performance & SLA Compliance

System performance MUST meet or exceed defined SLAs and support measurable efficiency goals.

- **Response Time**: API endpoints <200ms p95, dashboard loads <1s
- **Background Jobs**: RPA tasks complete within workflow SLAs (24-48h phases)
- **Scalability**: Support 100 concurrent users, 1000 active opportunities
- **Database Queries**: N+1 queries forbidden; all list endpoints MUST paginate
- **Document Generation**: <5s for standard templates, <30s for complex multi-section documents
- **Platform Integration**: Respect rate limits (official APIs > scraping > RPA), implement
  exponential backoff
- **Monitoring**: SLA tracking dashboards with alerting on 80% threshold (escalation at 90%)
- **Efficiency Metrics**: Automation success rate ≥80%, cycle time reduction ≥20%, rework rate
  reduction ≥30%

**Rationale**: The system's value proposition is reducing cycle time and improving coverage.
Performance directly impacts user trust and business KPIs. SLA violations can result in missed
bid deadlines (high business impact).

### V. Security & Compliance First

Security, privacy, and compliance MUST be enforced at design time, not retrofitted.

- **RBAC Enforcement**: Least privilege, project-level and section-level access controls (roles:
  Admin, BidManager, Reviewer, RPAOps, Viewer)
- **Audit Logging**: ALL actions logged to `audit_log` with actor, action, target, timestamp
  (immutable records)
- **Data Privacy**: Sensitive data masking, watermarking on exports, encryption at rest and in
  transit
- **Platform Compliance**: NEVER bypass security controls, rate limits, or TOS (follow
  `docs/04-security-compliance/scraping_policy.md`)
- **Human-in-Loop**: AI-generated content (clarifications, drafts) MUST have human review gates
- **Sensitive Word Filtering**: Mandatory for all user-generated content and AI outputs
- **Input Validation**: All user inputs sanitized; SQL injection, XSS, CSRF protections mandatory
- **Secrets Management**: No credentials in code/config; use environment variables or secret
  managers

**Rationale**: The system handles confidential bid data, financial information, and integrates
with government procurement platforms. Security breaches can result in legal liability, platform
bans, or competitive disadvantages.

### VI. Observability & Audit Trails

Every system action MUST be traceable, debuggable, and measurable.

- **Structured Logging**: JSON logs with correlation IDs, severity levels, context (user, tender,
  workflow phase)
- **Metrics Collection**: SLA tracking, automation success rates, error rates, performance metrics
- **Error Tracking**: All exceptions captured with stack traces, context, and user impact severity
- **RPA Audit Trail**: Screenshot naming convention
  `<platform>/<step>_<YYYYMMDD-HHMMSS>_<status>.png`
- **Version Tracking**: Documents, budgets, decisions track versions with diff capabilities
- **Escalation Paths**: Blocking issues trigger notifications → manager escalation → fallback
  procedures
- **Alerting**: SLA breaches, RPA failures, platform integration errors trigger real-time alerts
- **Compliance Reports**: Audit logs exportable for compliance reviews (actor, action, timestamp,
  outcome)

**Rationale**: Bid processes are high-stakes, time-sensitive, and involve multiple stakeholders.
When issues arise, rapid root cause analysis and accountability tracking are critical.
Observability enables continuous improvement and KPI measurement.

## Technical Standards

### Technology Stack Constraints

- **Workflow Engine**: Lightweight state machine + APScheduler (avoid complex orchestration
  frameworks)
- **Background Jobs**: Celery or Sidekiq for async execution
- **Database**: PostgreSQL or MySQL (schema defined in
  `docs/03-architecture/data-model/schema.sql`)
- **Storage**: Object storage for documents and attachments (versioned, immutable)
- **Frontend**: Dashboard/calendar/inbox with modern framework (React/Vue preferred for component
  reusability)
- **Integration**: RPA libraries (Selenium/Playwright) with platform-specific playbooks
- **API Standards**: RESTful, versioned (URL prefix or header), idempotent writes, unified error
  codes

### Service Boundaries (Enforce Separation of Concerns)

1. **Opportunity Management**: Aggregation, deduplication, subscriptions
2. **Document & Templates**: Template library, variables, generation, consistency validation
3. **Budget & Costing**: Cost items, versions, strategies, import/export
4. **Approval & Review**: Task assignment, annotations, gate rules, SLA tracking
5. **Submission & Receipt**: RPA/e-bidding, receipt validation, archival
6. **Compliance & Audit**: RBAC, audit trails, privacy, watermarking
7. **Notification Center**: IM/email notifications, calendar invites, escalations

**Cross-service communication**: Via well-defined APIs or event queues (avoid tight coupling).

### Database Standards

- **Schema Versioning**: All schema changes via migrations (Alembic/Flyway)
- **Normalization**: 3NF minimum for core entities; denormalization ONLY with justification
- **Indexing**: All foreign keys indexed; query performance tested before production
- **Transactions**: ACID guarantees for state transitions (e.g., tender status changes)
- **Soft Deletes**: Use `deleted_at` timestamps for audit trail preservation

### API Design Standards

Per `docs/06-delivery/api/api-guidelines.md`:

- **Versioning**: Backward compatibility priority; breaking changes require MAJOR version bump
- **Idempotency**: Write operations MUST support idempotency keys
- **Error Responses**: Layered 4xx (client errors) / 5xx (server errors) with error codes and
  messages
- **Pagination**: `limit/offset` or `cursor`-based with unified list response structure
- **Rate Limiting**: Document and enforce rate limits for all public endpoints

## Development Workflow

### Planning & Staging (MANDATORY for Complex Features)

Break work into 3-5 stages documented in `IMPLEMENTATION_PLAN.md` (template:
`docs/07-project/templates/IMPLEMENTATION_PLAN.md`):

```markdown
## Stage N: [Name]
**Goal**: [Specific deliverable]
**Success Criteria**: [Testable outcomes]
**Tests**: [Specific test cases]
**Status**: [Not Started|In Progress|Complete]
```

**Usage guidance**: Create this file at repo root when working on complex features. Update status
as you progress. Remove when all stages complete. Do not commit long-term - this is an ephemeral
progress tracker.

For feature-level planning using the speckit workflow, see `.specify/templates/plan-template.md`.

### Implementation Flow (Red-Green-Refactor)

1. **Understand**: Study existing patterns in codebase
2. **Test**: Write test first (red) - test MUST fail
3. **Implement**: Minimal code to pass (green)
4. **Refactor**: Clean up with tests passing
5. **Commit**: Clear message linking to plan

### Quality Gates (Definition of Done)

Every commit MUST:

- ✅ Compile successfully
- ✅ Pass all existing tests
- ✅ Include tests for new functionality
- ✅ Pass linters/formatters (no `--no-verify` bypasses)
- ✅ Include clear commit message explaining "why"
- ✅ Update documentation if API/behavior changes

### When Stuck (Maximum 3 Attempts Rule)

After 3 failed attempts, STOP and:

1. **Document failures**: What you tried, specific errors, hypotheses
2. **Research alternatives**: Find 2-3 similar implementations in codebase or community
3. **Question fundamentals**: Is this the right abstraction? Can it be simpler?
4. **Try different angle**: Different library, pattern, or architectural approach

**NEVER**: Disable tests, commit broken code, or bypass review processes when blocked.

### RPA Automation Standards

Per `docs/05-automation/rpa/platform_playbooks/`:

- **Playbook Structure**: Login → Registration/Clarification → Purchase/Download → Upload →
  Receipt
- **Logging**: Screenshots with naming `<platform>/<step>_<YYYYMMDD-HHMMSS>_<status>.png`
- **Attachments**: Path convention `<bidId>/<phase>/<originalName>.<ext>` with hash preservation
- **Error Handling**: Retry logic (exponential backoff), fallback to manual mode, escalation
  alerts
- **Compliance**: MUST follow `docs/04-security-compliance/scraping_policy.md` - NEVER bypass
  security

### AI Integration Standards

Per `docs/05-automation/ai/prompts.md`:

- **Notice Parsing**: Structured field extraction + gap analysis (rule-based fallback required)
- **Draft Generation**: Outline → module assembly → variable substitution (with sensitive word
  filtering)
- **Clarification Drafts**: Issue identification → clause citation → suggested wording
- **Human Review Gate**: ALL AI outputs MUST be reviewed by qualified personnel before use

## Governance

### Constitution Authority

This constitution supersedes conflicting practices in other documentation. In case of conflict:

1. Constitution principles take precedence
2. Technical standards in `docs/03-architecture/` provide implementation guidance
3. Process documentation in `docs/02-process/` aligns workflows with principles

### Amendment Procedure

Constitution changes require:

1. **Proposal**: Document proposed change with rationale and impact analysis
2. **Approval**: At least 1 project owner review
3. **Version Bump**: Follow semantic versioning (MAJOR.MINOR.PATCH)
   - **MAJOR**: Backward incompatible principle removals or redefinitions
   - **MINOR**: New principles or materially expanded sections
   - **PATCH**: Clarifications, wording fixes, non-semantic refinements
4. **Migration Plan**: Update all dependent templates (plan, spec, tasks, commands)
5. **Communication**: Notify all contributors of changes

### Compliance Review

- **Pre-commit**: Linters, formatters, test suites enforce standards automatically
- **Code Review**: All PRs verified for principle adherence by reviewers
- **Quarterly Audits**: Review codebase for compliance drift; refactor as needed
- **Complexity Justification**: Violations MUST be documented in
  `docs/07-project/implementation-plan.md` Complexity Tracking section

### Runtime Development Guidance

Day-to-day development guidance lives in `CLAUDE.md` (project root). This file provides:

- Quick reference to architecture and standards
- Common workflows and playbooks
- Links to detailed documentation
- Agent-specific guidance for AI assistants

**Version**: 1.0.0 | **Ratified**: 2025-10-08 | **Last Amended**: 2025-10-08
