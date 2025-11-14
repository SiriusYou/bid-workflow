# Data Model Entities: Intelligent Bid Workflow Hub

**Created**: 2025-10-09
**Status**: Draft
**Purpose**: Define all database entities with attributes, relationships, and validation rules

This document defines the complete data model for the Intelligent Bid Workflow Hub, mapping functional requirements to database schema. All entity definitions are technology-agnostic at the specification level, with PostgreSQL-specific implementation guidance provided.

---

## Entity Definitions

### 1. Opportunity

**Purpose**: Represents a tender opportunity discovered from external government procurement platforms.

**Attributes**:
- `id`: UUID, primary key
- `source_platform`: String (enum: 'ccgp_central', 'shanghai_zfcg', 'guangdong_zfcg', 'beijing_ggzy'), indexed
- `tender_title`: Text, full-text searchable
- `publishing_agency`: Text
- `budget_min`: Decimal (nullable)
- `budget_max`: Decimal (nullable)
- `budget_currency`: String, default 'CNY'
- `publication_date`: Timestamp, indexed
- `deadline`: Timestamp, indexed (nullable)
- `opportunity_url`: Text (URL)
- `match_score`: Float (0.0-1.0), indexed for sorting
- `status`: String (enum: 'active', 'inactive', 'converted', 'validation_failed'), indexed, default 'active'
- `validation_errors`: Text Array (nullable, human-readable validation failure reasons)
- `raw_content`: JSONB (original scraped data)
- `created_at`: Timestamp, default NOW()
- `updated_at`: Timestamp

**Validation Rules** (per FR-037):
- `source_platform` must be one of supported platforms
- `tender_title` required, max 500 chars
- `budget_min` ≤ `budget_max` (if both provided)
- `opportunity_url` must be valid URL format
- `match_score` range: 0.0-1.0

**Relationships**:
- One-to-Many with Subscription Matches
- One-to-One with Bid Project (when converted)

**Indexes**:
```sql
CREATE INDEX idx_opportunities_source ON opportunities(source_platform);
CREATE INDEX idx_opportunities_publication_date ON opportunities(publication_date DESC);
CREATE INDEX idx_opportunities_status ON opportunities(status);
CREATE INDEX idx_opportunities_match_score ON opportunities(match_score DESC);
CREATE INDEX idx_opportunities_fulltext ON opportunities USING gin(to_tsvector('simple', tender_title || ' ' || publishing_agency));
```

---

### 2. Subscription

**Purpose**: User's saved search criteria for automated opportunity alerts (FR-003, FR-004, FR-005).

**Attributes**:
- `id`: UUID, primary key
- `owner_user_id`: UUID, foreign key to User, indexed
- `name`: String (user-defined subscription name), max 100 chars
- `keywords`: Text Array (e.g., ['construction', 'IT services'])
- `regions`: Text Array (e.g., ['Shanghai', 'Beijing'])
- `budget_min`: Decimal (nullable)
- `budget_max`: Decimal (nullable)
- `notification_channels`: JSONB with boolean flags
  - `dingtalk`: Boolean, default true
  - `email`: Boolean, default true
  - `calendar`: Boolean, default false
- `notification_frequency`: String (enum: 'realtime', 'daily_digest', 'weekly_digest'), default 'realtime'
- `is_active`: Boolean, default true
- `match_count_7d`: Integer, default 0 (rolling 7-day match count for analytics)
- `created_at`: Timestamp
- `last_matched_at`: Timestamp (nullable, tracks last match timestamp)

**Validation Rules** (per FR-005, FR-006):
- `keywords` array must have 1-10 elements
- `budget_min` ≤ `budget_max` (if both provided)
- `notification_frequency` must be one of: 'realtime', 'daily_digest', 'weekly_digest'
- At least one notification channel must be enabled (dingtalk, email, or calendar = true)

**Relationships**:
- Many-to-One with User
- Many-to-Many with Opportunity (via subscription_matches join table)

**Indexes**:
```sql
CREATE INDEX idx_subscriptions_owner_user ON subscriptions(owner_user_id);
CREATE INDEX idx_subscriptions_active ON subscriptions(is_active) WHERE is_active = true;
```

---

### 3. Subscription Match (Join Table)

**Purpose**: Tracks which opportunities matched which subscriptions (for audit and notification dedup).

**Attributes**:
- `subscription_id`: UUID, foreign key to Subscription
- `opportunity_id`: UUID, foreign key to Opportunity
- `match_score`: Float (0.0-1.0)
- `matched_at`: Timestamp, default NOW()
- `notified`: Boolean, default false (tracks if notification sent)

**Primary Key**: Composite (`subscription_id`, `opportunity_id`)

**Indexes**:
```sql
CREATE INDEX idx_subscription_matches_notified ON subscription_matches(notified, matched_at) WHERE notified = false;
```

---

### 4. Bid Project

**Purpose**: Active bidding effort converted from an opportunity (FR-006, FR-008, FR-014).

**Attributes**:
- `id`: UUID, primary key
- `opportunity_id`: UUID, foreign key to Opportunity (nullable if manual creation)
- `project_title`: Text, required
- `tender_source_url`: Text (URL)
- `budget`: Decimal (nullable)
- `budget_currency`: String, default 'CNY'
- `clarification_deadline`: Timestamp (nullable), indexed
- `submission_deadline`: Timestamp (required), indexed
- `bid_opening_date`: Timestamp (nullable)
- `status`: String (enum: 'screening', 'preparation', 'review', 'submission_pending', 'submitted', 'archived'), indexed, default 'screening'
- `assigned_bid_manager_id`: UUID, foreign key to User
- `team_member_ids`: UUID Array (foreign keys to User)
- `deleted_at`: Timestamp (nullable, soft delete for rollback support per FR-026)
- `conversion_source_id`: UUID (nullable, FK → Opportunity for rollback tracking per FR-026)
- `created_at`: Timestamp
- `updated_at`: Timestamp

**State Transitions** (per FR-008, FR-014):
```
screening → preparation → review → submission_pending → submitted → archived
```

**Validation Rules** (per FR-037):
- `submission_deadline` must be future date (at creation)
- If `clarification_deadline` exists, must be before `submission_deadline`
- If `bid_opening_date` exists, must be after `submission_deadline`
- `status` transitions must follow allowed state machine paths

**Relationships**:
- One-to-One with Opportunity (if converted)
- Many-to-One with User (bid manager)
- Many-to-Many with User (team members, via array)
- One-to-Many with Generated Document
- One-to-Many with Review Task

**Indexes**:
```sql
CREATE INDEX idx_bid_projects_status ON bid_projects(status);
CREATE INDEX idx_bid_projects_submission_deadline ON bid_projects(submission_deadline);
CREATE INDEX idx_bid_projects_assigned_manager ON bid_projects(assigned_bid_manager_id);
```

---

### 5. Document Template

**Purpose**: Reusable document template with variables and modular content (FR-015, FR-016, FR-017).

**Attributes**:
- `id`: UUID, primary key
- `name`: String, unique, max 200 chars
- `category`: String (enum: 'proposal', 'technical', 'financial', 'qualification'), indexed
- `file_path`: Text (object storage path, e.g., 's3://templates/proposal_v2.docx')
- `description`: Text (nullable)
- `defined_variables`: JSONB Array
  - Each variable: `{name: String, type: String, default_value: String|null, required: Boolean}`
- `content_modules`: JSONB Array
  - Each module: `{id: String, name: String, description: String, is_default: Boolean}`
- `version`: Integer, default 1
- `is_active`: Boolean, default true
- `created_by_user_id`: UUID, foreign key to User
- `created_at`: Timestamp
- `updated_at`: Timestamp

**Validation Rules** (per FR-037):
- `defined_variables` must be valid JSON array
- Variable `name` must match pattern `^[A-Z_][A-Z0-9_]*$` (e.g., TENDER_NAME, BUDGET)
- Variable `type` must be one of: 'string', 'number', 'date', 'boolean'
- `file_path` must point to existing object in storage

**Relationships**:
- One-to-Many with Generated Document

**Indexes**:
```sql
CREATE INDEX idx_document_templates_category ON document_templates(category);
CREATE INDEX idx_document_templates_active ON document_templates(is_active) WHERE is_active = true;
```

---

### 6. Generated Document

**Purpose**: Document instance created from a template for a specific bid project (FR-018, FR-019, FR-020, FR-021, FR-022).

**Attributes**:
- `id`: UUID, primary key
- `bid_project_id`: UUID, foreign key to Bid Project, indexed
- `template_id`: UUID, foreign key to Document Template
- `template_snapshot`: JSONB (copy of template metadata at generation time)
- `generated_by_user_id`: UUID, foreign key to User
- `generation_timestamp`: Timestamp, default NOW()
- `variable_values`: JSONB (key-value pairs of resolved variables)
- `selected_modules`: Text Array (IDs of content modules included)
- `file_path`: Text (object storage path for generated file)
- `file_format`: String (enum: 'docx', 'pdf')
- `file_size_bytes`: BigInt
- `version_number`: Integer, default 1 (increments per regeneration)
- `review_status`: String (enum: 'draft', 'in_review', 'approved', 'rejected'), indexed, default 'draft'
- `is_current_version`: Boolean, default true (only one per bid_project + template can be current)

**Validation Rules** (per FR-037):
- `variable_values` must contain all required variables from template
- `file_path` must point to existing object in storage
- Generation must complete within 30s SLA (monitored, not enforced in DB)

**Relationships**:
- Many-to-One with Bid Project
- Many-to-One with Document Template
- Many-to-One with User (generator)
- One-to-Many with Review Task

**Indexes**:
```sql
CREATE INDEX idx_generated_documents_bid_project ON generated_documents(bid_project_id);
CREATE INDEX idx_generated_documents_review_status ON generated_documents(review_status);
CREATE INDEX idx_generated_documents_current ON generated_documents(bid_project_id, is_current_version) WHERE is_current_version = true;
```

---

### 7. Review Task

**Purpose**: Assignment for a reviewer to evaluate a document (FR-023, FR-024, FR-026, FR-027, FR-028, FR-029).

**Attributes**:
- `id`: UUID, primary key
- `document_id`: UUID, foreign key to Generated Document, indexed
- `assigned_reviewer_id`: UUID, foreign key to User (reviewer), indexed
- `assigner_user_id`: UUID, foreign key to User (who assigned the task)
- `review_deadline`: Timestamp, indexed
- `assigned_date`: Timestamp, default NOW()
- `completed_date`: Timestamp (nullable)
- `approval_status`: String (enum: 'pending', 'approved', 'rejected', 'needs_revision'), indexed, default 'pending'
- `is_mandatory_gate`: Boolean, default false (blocks submission if true and not approved)
- `escalation_recipient_id`: UUID, foreign key to User (nullable, typically reviewer's manager)
- `escalated_at`: Timestamp (nullable, set when escalation triggered)

**Validation Rules** (per FR-037):
- `review_deadline` must be future date (at creation)
- `approval_status` can only transition: pending → (approved|rejected|needs_revision)
- `completed_date` must be set when `approval_status` changes from 'pending'

**Relationships**:
- Many-to-One with Generated Document
- Many-to-One with User (reviewer)
- Many-to-One with User (assigner)
- One-to-Many with Review Comment

**Indexes**:
```sql
CREATE INDEX idx_review_tasks_document ON review_tasks(document_id);
CREATE INDEX idx_review_tasks_reviewer ON review_tasks(assigned_reviewer_id);
CREATE INDEX idx_review_tasks_deadline ON review_tasks(review_deadline) WHERE approval_status = 'pending';
CREATE INDEX idx_review_tasks_mandatory_pending ON review_tasks(document_id, is_mandatory_gate, approval_status) WHERE is_mandatory_gate = true AND approval_status = 'pending';
```

---

### 8. Review Comment

**Purpose**: Feedback annotation provided by a reviewer on a document (FR-025, FR-032).

**Attributes**:
- `id`: UUID, primary key
- `review_task_id`: UUID, foreign key to Review Task, indexed
- `commenter_user_id`: UUID, foreign key to User
- `comment_text`: Text
- `document_section_reference`: JSONB
  - `page`: Integer (nullable)
  - `paragraph`: Integer (nullable)
  - `line`: Integer (nullable)
  - `section_title`: String (nullable)
- `comment_type`: String (enum: 'inline', 'section', 'general'), default 'general'
- `timestamp`: Timestamp, default NOW()
- `is_resolved`: Boolean, default false
- `resolved_by_user_id`: UUID, foreign key to User (nullable)
- `resolved_at`: Timestamp (nullable)
- `yjs_annotation_id`: String (nullable, for real-time collaboration CRDT sync)

**Validation Rules** (per FR-037):
- `comment_text` required, max 5000 chars
- If `comment_type` is 'inline' or 'section', `document_section_reference` must be provided

**Relationships**:
- Many-to-One with Review Task
- Many-to-One with User (commenter)

**Indexes**:
```sql
CREATE INDEX idx_review_comments_task ON review_comments(review_task_id);
CREATE INDEX idx_review_comments_unresolved ON review_comments(review_task_id, is_resolved) WHERE is_resolved = false;
```

---

### 9. Audit Log Entry

**Purpose**: Immutable record of all significant system actions for compliance (FR-034, FR-038, FR-030).

**Attributes**:
- `id`: UUID, primary key
- `actor_user_id`: UUID, foreign key to User (nullable if system action)
- `actor_type`: String (enum: 'user', 'system', 'rpa_worker'), default 'user'
- `action_type`: String (enum: 'opportunity_converted', 'document_generated', 'review_approved', 'review_rejected', 'project_submitted', 'aggregation_failed', 'gate_cleared'), indexed
- `target_entity_type`: String (enum: 'opportunity', 'bid_project', 'document', 'review_task', 'subscription')
- `target_entity_id`: UUID (generic foreign key, not enforced by DB)
- `timestamp`: Timestamp, default NOW(), indexed
- `outcome`: String (enum: 'success', 'failure', 'pending'), default 'success'
- `severity`: String (enum: 'info', 'warning', 'error', 'critical'), default 'info'
- `metadata`: JSONB (additional context, e.g., error details, old/new values)

**Immutability Enforcement**:
- No UPDATE or DELETE allowed (database-level trigger or ORM constraint)
- Append-only table

**Validation Rules**:
- `action_type` must be valid enum value
- `timestamp` must be in past or NOW() (no future dates)

**Relationships**:
- Many-to-One with User (actor)
- Soft reference to target entities (no enforced FK)

**Indexes**:
```sql
CREATE INDEX idx_audit_log_actor ON audit_log(actor_user_id, timestamp DESC);
CREATE INDEX idx_audit_log_target ON audit_log(target_entity_type, target_entity_id, timestamp DESC);
CREATE INDEX idx_audit_log_action_type ON audit_log(action_type, timestamp DESC);
CREATE INDEX idx_audit_log_timestamp ON audit_log(timestamp DESC);
```

---

### 10. User (Reference Entity)

**Purpose**: System users with RBAC roles (FR-033). Defined here for foreign key relationships; full implementation in existing project schema.

**Attributes** (minimal for this feature):
- `id`: UUID, primary key
- `username`: String, unique
- `email`: String, unique
- `role`: String (enum: 'admin', 'bid_manager', 'reviewer_legal', 'reviewer_finance', 'reviewer_technical', 'rpa_ops', 'viewer'), indexed
- `is_active`: Boolean, default true
- `manager_id`: UUID, foreign key to User (nullable, for escalation paths)

**RBAC Permissions Matrix** (per `docs/04-security-compliance/rbac.md`):

| Role | Opportunity | Subscription | Bid Project | Document | Review Task |
|------|-------------|--------------|-------------|----------|-------------|
| **Admin** | Full | Full | Full | Full | Full |
| **BidManager** | Read, Convert | CRUD (own) | CRUD (assigned) | CRUD (project) | Assign, View |
| **Reviewer** | - | - | Read (assigned) | Read (assigned) | CRUD (assigned) |
| **RPAOps** | Read | - | Read | - | - |
| **Viewer** | Read | - | Read | Read | Read |

---

### 11. Notification (Transient/Queue Entity)

**Purpose**: Tracks notification delivery attempts for audit trail (FR-004, FR-005, FR-011, FR-038).

**Attributes**:
- `id`: UUID, primary key
- `recipient_user_id`: UUID, foreign key to User, indexed
- `notification_type`: String (enum: 'opportunity_match', 'deadline_reminder', 'review_assigned', 'escalation', 'system_alert'), indexed
- `channel`: String (enum: 'email', 'im', 'inbox', 'calendar'), indexed
- `subject`: String, max 200 chars
- `body`: Text
- `metadata`: JSONB (e.g., `{opportunity_id, bid_project_id, deadline_type}`)
- `queued_at`: Timestamp, default NOW()
- `sent_at`: Timestamp (nullable)
- `delivered_at`: Timestamp (nullable, from webhook)
- `status`: String (enum: 'queued', 'sending', 'sent', 'delivered', 'failed'), indexed, default 'queued'
- `failure_reason`: Text (nullable)
- `retry_count`: Integer, default 0

**Lifecycle** (transient, retained for 90 days):
1. Created when notification triggered
2. Picked up by Celery worker
3. Sent to provider (DirectMail, DingTalk)
4. Status updated via webhook callback
5. Archived after 90 days (for compliance reporting)

**Indexes**:
```sql
CREATE INDEX idx_notifications_recipient ON notifications(recipient_user_id, queued_at DESC);
CREATE INDEX idx_notifications_status_queued ON notifications(status, queued_at) WHERE status IN ('queued', 'sending');
CREATE INDEX idx_notifications_type_channel ON notifications(notification_type, channel, queued_at DESC);
```

---

### 12. Platform Poll State

**Purpose**: Tracks incremental polling timestamps per platform to avoid full-scan overhead and enable delta-based aggregation.

**Attributes**:
- `id`: UUID, primary key
- `platform`: String (enum: 'ccgp_central', 'shanghai_zfcg', 'guangdong_zfcg', 'beijing_ggzy'), unique
- `last_successful_poll_timestamp`: Timestamp (nullable, tracks last successful poll completion)
- `last_poll_attempt_timestamp`: Timestamp (nullable, tracks last poll attempt regardless of outcome)
- `last_poll_status`: String (enum: 'success', 'failure', 'in_progress'), default 'success'
- `last_poll_error`: Text (nullable, error message from last failed attempt)
- `last_new_opportunity_timestamp`: Timestamp (nullable, publication_date of most recent opportunity discovered)
- `poll_count_24h`: Integer, default 0 (rolling count reset daily, for monitoring)
- `failure_count_24h`: Integer, default 0 (rolling count reset daily, for health status)
- `created_at`: Timestamp, default NOW()
- `updated_at`: Timestamp

**Validation Rules**:
- `platform` must be one of supported platforms
- `last_successful_poll_timestamp` ≤ `last_poll_attempt_timestamp` (if both exist)
- `last_poll_status` must be consistent with error field (failure requires error message)

**Relationships**:
- No direct foreign keys (reference entity for polling coordination)

**Usage Pattern**:
1. Before poll: Read `last_new_opportunity_timestamp` for platform
2. Query platform API with `publication_date > last_new_opportunity_timestamp`
3. After poll: Update `last_successful_poll_timestamp` and `last_new_opportunity_timestamp`
4. On failure: Update `last_poll_attempt_timestamp`, `last_poll_status='failure'`, increment `failure_count_24h`

**Indexes**:
```sql
CREATE UNIQUE INDEX idx_platform_poll_state_platform ON platform_poll_state(platform);
CREATE INDEX idx_platform_poll_state_status ON platform_poll_state(last_poll_status, updated_at DESC);
```

---

### 13. RPA Intervention Queue

**Purpose**: Persistent storage for RPA tasks paused for manual operator intervention (2FA, CAPTCHA, etc.), complementing Redis ephemeral state.

**Attributes**:
- `id`: UUID, primary key
- `tender_id`: Integer, indexed (bid project ID, can be -1 for pre-conversion opportunities)
- `platform`: String (enum: 'ccgp_central', 'shanghai_zfcg', 'guangdong_zfcg', 'beijing_ggzy'), indexed
- `step`: String (RPA step that triggered pause, e.g., 'sms_code_entry', 'captcha_challenge')
- `input_type_required`: String (enum: 'sms_code', 'captcha_solution', 'password', 'other')
- `paused_at`: Timestamp, default NOW(), indexed
- `timeout_at`: Timestamp (paused_at + 180s), indexed
- `submission_deadline`: Timestamp (nullable, for priority scoring)
- `priority_score`: Float (0.0-1.0, calculated from timeout proximity + deadline proximity)
- `status`: String (enum: 'active', 'timeout', 'resolved'), indexed, default 'active'
- `operator_instructions`: Text (nullable, context for operator)
- `screenshot_path`: Text (nullable, object storage path for UI screenshot)
- `redis_key`: String (nullable, corresponding Redis key: `rpa_pause:{tender_id}`)
- `resolved_at`: Timestamp (nullable)
- `resolved_by_user_id`: UUID, foreign key to User (nullable)
- `operator_input_type`: String (nullable, echo of input_type_required for audit)
- `operator_notes`: Text (nullable, max 1000 chars)
- `created_at`: Timestamp, default NOW()

**Validation Rules**:
- `timeout_at` must be exactly `paused_at + 180 seconds`
- `status` transitions: active → (resolved|timeout)
- If `status='resolved'`, `resolved_at` and `resolved_by_user_id` must be set
- `priority_score` must be in range 0.0-1.0

**Relationships**:
- Many-to-One with User (operator who resolved, nullable)
- Soft reference to Bid Project via tender_id (no FK due to pre-conversion cases)

**Lifecycle**:
1. Created when RPA worker pauses with Redis state
2. Status='active' during 180s intervention window
3. Operator resolves via API → status='resolved'
4. Or timeout expires → background job sets status='timeout'
5. Kept for 30 days for analytics, then hard deleted

**Indexes**:
```sql
CREATE INDEX idx_rpa_intervention_tender ON rpa_intervention_queue(tender_id);
CREATE INDEX idx_rpa_intervention_platform ON rpa_intervention_queue(platform);
CREATE INDEX idx_rpa_intervention_status ON rpa_intervention_queue(status, paused_at DESC);
CREATE INDEX idx_rpa_intervention_active_timeout ON rpa_intervention_queue(timeout_at) WHERE status = 'active';
CREATE INDEX idx_rpa_intervention_priority ON rpa_intervention_queue(priority_score DESC, paused_at ASC) WHERE status = 'active';
```

---

## Data Retention & Archival

**Retention Policies** (per constitution Section VI):

| Entity | Retention Period | Archival Strategy |
|--------|------------------|-------------------|
| **Opportunity** | 2 years | Soft delete (status='archived') |
| **Bid Project** | Indefinite (compliance) | Status transition to 'archived', files moved to cold storage |
| **Generated Document** | Indefinite (compliance) | Files moved to glacier storage after 1 year |
| **Review Task/Comment** | Indefinite (audit) | Keep in primary DB |
| **Audit Log Entry** | 7 years (compliance) | Partition by year, archive to append-only storage |
| **Notification** | 90 days | Hard delete (not compliance-critical) |
| **Platform Poll State** | Indefinite (operational) | Keep in primary DB (small table, ~4-10 rows) |
| **RPA Intervention Queue** | 30 days | Hard delete after resolution (analytics only) |

---

## Migration Strategy

**Phased Migration** (aligns with implementation roadmap):

**Phase 1** (Week 1-2): Core tables
- User (already exists)
- Opportunity, Subscription, Subscription Match
- Audit Log Entry, Notification

**Phase 2** (Week 3-4): Project management
- Bid Project

**Phase 3** (Week 5-6): Document management
- Document Template, Generated Document

**Phase 4** (Week 7-8): Review workflows
- Review Task, Review Comment

**Rollback Strategy**: All migrations reversible via down migrations; database backups before each phase.

---

**Cross-References**:
- Full PostgreSQL schema: `docs/03-architecture/data-model/schema.sql`
- RBAC model: `docs/04-security-compliance/rbac.md`
- API contracts: `docs/06-delivery/api/openapi-spec.yaml`
- Technology decisions: `docs/03-architecture/technology-decisions.md`
