# Opportunity Conversion Workflow

**Created**: 2025-11-13
**Purpose**: Define the opportunity-to-bid-project conversion workflow including triggers, rollback, and audit trail
**Related Requirements**: FR-022, FR-023, FR-024, FR-025, FR-026

---

## Overview

The opportunity conversion workflow transforms a discovered tender opportunity into an active bid project, initializing project management infrastructure and triggering downstream workflows.

**Key Principles**:
- **Single Responsibility**: Conversion handles metadata transfer only; workflow triggers are separate operations
- **Idempotency**: Duplicate conversions prevented via opportunity status check
- **Audit Trail**: All conversions logged with rollback preservation per Constitution VI
- **Performance**: <5s p95 for complete conversion + triggers per FR-025

---

## Conversion Process Flow

### Phase 1: Validation

**Input**: `opportunity_id`, `user_id` (must have BidManager role)

**Validations** (per FR-024):
1. ✅ Opportunity exists and status ≠ "converted"
2. ✅ User has "BidManager" role (RBAC check)
3. ✅ Opportunity deadline is future date (not expired)
4. ✅ No existing bid_project with same `conversion_source_id`

**Exit Conditions**:
- ❌ Validation fails → Return 409 Conflict with error message, no database changes
- ✅ Validation passes → Proceed to Phase 2

---

### Phase 2: Creation

**Actions** (per FR-022, FR-023):
1. **Create bid_project record**:
   - `project_title` ← `opportunity.tender_title`
   - `tender_source_url` ← `opportunity.opportunity_url`
   - `budget` ← `opportunity.budget_max` (or average if range)
   - `submission_deadline` ← `opportunity.deadline`
   - `assigned_bid_manager_id` ← `user_id`
   - `status` ← 'screening' (initial state)
   - `conversion_source_id` ← `opportunity_id` (for rollback tracking)

2. **Update opportunity record**:
   - `status` ← 'converted'
   - Link to created bid_project (reverse FK)

3. **Write audit_log entry**:
   ```json
   {
     "actor_user_id": user_id,
     "action_type": "opportunity_converted",
     "target_entity_type": "bid_project",
     "target_entity_id": new_bid_project_id,
     "outcome": "success",
     "metadata": {
       "opportunity_id": opportunity_id,
       "conversion_timestamp": NOW(),
       "source_platform": opportunity.source_platform
     }
   }
   ```

**Transaction Boundary**: Steps 1-3 execute in single database transaction (atomic)

---

### Phase 3: Post-Conversion Triggers

**Trigger Execution** (per FR-025):

**Performance SLA**: All triggers complete within 5 seconds (p95)

**Trigger 1: Calendar Entries**
- **Action**: Create calendar invites for deadline reminders
- **Deadlines**:
  - T-3 days (document preparation reminder)
  - T-1 day (submission deadline reminder)
- **Implementation**: `NotificationService.create_calendar_invite()`
- **Failure Handling**: Log ERROR to audit_log + Sentry alert, continue other triggers

**Trigger 2: Team Assignment**
- **Action**: Assign default team members
- **Rules**:
  - BidManager ← conversion user (already set)
  - Viewers ← inherited from subscription owner's team (if opportunity matched subscription)
- **Implementation**: `RBACService.assign_default_team()`
- **Failure Handling**: Log ERROR, team can be manually assigned via dashboard

**Trigger 3: Document Checklist Initialization**
- **Action**: Extract tender requirements from `opportunity.raw_content`
- **Output**: Create initial document checklist items
- **Implementation**: Parse JSONB raw_content for requirement sections
- **Failure Handling**: Log ERROR, checklist can be manually created

**Error Handling Strategy**:
- **Trigger failures are NON-BLOCKING**: Conversion succeeds even if triggers fail
- **Failed triggers logged to audit_log**:
  ```json
  {
    "action_type": "conversion_trigger_failed",
    "severity": "error",
    "metadata": {"trigger": "calendar_entry", "error": "API rate limit"}
  }
  ```
- **Sentry alerts**: Trigger failures alert administrators for investigation

---

## Rollback Process

**Purpose**: Undo conversion to restore opportunity to "new" status (per FR-026)

### Rollback Scope

**What Gets Rolled Back**:
- ✅ Opportunity status → "new" (from "converted")
- ✅ Bid project → soft deleted (`deleted_at` timestamp set)

**What Gets Preserved** (audit trail integrity):
- ✅ Notifications sent (email/DingTalk/calendar invites remain)
- ✅ Original conversion audit_log entry (immutable)
- ✅ Bid project record (soft delete, not hard delete)
- ✅ New rollback audit_log entry created

### Rollback Procedure

**Input**: `bid_project_id`, `user_id`, `rollback_reason`

**Validations**:
1. ✅ Bid project exists and `deleted_at IS NULL`
2. ✅ Bid project status = 'screening' (cannot rollback if work started)
3. ✅ User has BidManager or Admin role

**Actions** (atomic transaction):
1. **Soft delete bid project**:
   - Set `bid_project.deleted_at = NOW()`
   - Keep record for audit trail

2. **Restore opportunity**:
   - Set `opportunity.status = 'new'`
   - Clear bid_project link (set FK to NULL)

3. **Write rollback audit_log**:
   ```json
   {
     "actor_user_id": user_id,
     "action_type": "conversion_rolled_back",
     "target_entity_type": "opportunity",
     "target_entity_id": opportunity_id,
     "metadata": {
       "bid_project_id": bid_project_id,
       "rollback_reason": rollback_reason,
       "rollback_timestamp": NOW()
     }
   }
   ```

**Performance**: <3s p95 per FR-026

**Idempotency**: Safe to call multiple times (checks `deleted_at IS NULL`)

---

## State Diagram

```
┌──────────────┐
│  Opportunity │
│ status="new" │
└──────┬───────┘
       │
       │ User triggers conversion (FR-022)
       │ Validation passes (FR-024)
       ↓
┌──────────────────────┐
│  Create bid_project  │
│  Update opportunity  │
│  Write audit_log     │
└──────┬───────────────┘
       │
       │ Transaction commits
       ↓
┌──────────────────────┐
│ Opportunity          │
│ status="converted"   │
├──────────────────────┤
│ Bid Project Created  │
│ status="screening"   │
└──────┬───────────────┘
       │
       │ Post-conversion triggers (FR-025)
       │ - Calendar entries
       │ - Team assignment
       │ - Document checklist
       ↓
┌──────────────────────┐
│ Project Ready        │
│ Dashboard displays   │
│ project details      │
└──────────────────────┘
       │
       │ Optional: Rollback (FR-026)
       │ if conversion was mistake
       ↓
┌──────────────────────┐
│ Bid Project          │
│ deleted_at=NOW()     │
├──────────────────────┤
│ Opportunity          │
│ status="new"         │
│ (restored)           │
└──────────────────────┘
```

---

## API Contract

### POST /opportunities/{opportunity_id}/convert

**Request**:
```json
{
  "confirm_metadata": true  // User acknowledges metadata transfer
}
```

**Success Response (201 Created)**:
```json
{
  "bid_project_id": "uuid",
  "project_title": "...",
  "submission_deadline": "2025-12-15T23:59:59Z",
  "conversion_timestamp": "2025-11-13T10:30:00Z",
  "triggers": {
    "calendar_entries": "success",
    "team_assignment": "success",
    "document_checklist": "success"
  }
}
```

**Error Responses**:
- `409 Conflict`: Opportunity already converted
- `403 Forbidden`: User lacks BidManager role
- `400 Bad Request`: Opportunity deadline expired

---

### POST /bid-projects/{bid_project_id}/rollback

**Request**:
```json
{
  "rollback_reason": "Duplicate conversion detected"
}
```

**Success Response (200 OK)**:
```json
{
  "opportunity_id": "uuid",
  "restored_status": "new",
  "bid_project_deleted_at": "2025-11-13T10:35:00Z",
  "rollback_timestamp": "2025-11-13T10:35:00Z"
}
```

**Error Responses**:
- `409 Conflict`: Bid project already in progress (status ≠ 'screening')
- `404 Not Found`: Bid project not found or already deleted
- `403 Forbidden`: User lacks required role

---

## Testing Requirements

### Contract Tests (per Constitution I)

**Test Coverage** (mandatory before implementation):

1. **Conversion Happy Path**:
   - ✅ Valid opportunity → bid project created
   - ✅ Opportunity status updated to "converted"
   - ✅ Audit log entry created
   - ✅ All triggers execute successfully

2. **Conversion Error Cases**:
   - ❌ Already converted opportunity → 409 Conflict
   - ❌ Non-BidManager user → 403 Forbidden
   - ❌ Expired deadline → 400 Bad Request
   - ❌ Trigger failure → Conversion succeeds, error logged

3. **Rollback Happy Path**:
   - ✅ Bid project soft deleted (`deleted_at` set)
   - ✅ Opportunity restored to "new"
   - ✅ Rollback audit log created
   - ✅ Notifications preserved (not reversed)

4. **Rollback Error Cases**:
   - ❌ Project in progress → 409 Conflict
   - ❌ Already deleted → 404 Not Found
   - ❌ Idempotency check → Safe to retry

5. **Performance Tests**:
   - ⏱️ Conversion + triggers < 5s p95
   - ⏱️ Rollback < 3s p95

---

## Implementation Checklist

**Phase 8 (US6 Conversion) Tasks**:
- [ ] T055: Implement conversion service in `backend/src/services/opportunity/conversion.py`
- [ ] T056: Write contract tests for conversion API
- [ ] T057: Implement validation checks (duplicate detection, role check)
- [ ] T058A: Implement post-conversion triggers
- [ ] T058B: Write contract tests for triggers
- [ ] T059A: Implement rollback mechanism
- [ ] T059B: Write integration tests for rollback
- [ ] T060: Frontend conversion button + confirmation modal

**Constitution Compliance**:
- ✅ Test-First Development (I): Contract tests written before implementation
- ✅ Code Quality (II): Clear, boring solution (deterministic validation + atomic transactions)
- ✅ Performance (IV): <5s conversion, <3s rollback (SLA tracked)
- ✅ Security (V): RBAC enforcement (BidManager role required)
- ✅ Observability (VI): Audit logging for all actions, Sentry alerts for trigger failures

---

**Cross-References**:
- Feature specification: `specs/001-opportunity-aggregation-subscription/spec.md` (FR-022 through FR-026)
- Data model: `docs/03-architecture/data-model/entities.md` (Bid Project entity)
- API specification: `docs/06-delivery/api/openapi-spec.yaml`
- Task breakdown: `specs/001-opportunity-aggregation-subscription/tasks.md` (Phase 8)
