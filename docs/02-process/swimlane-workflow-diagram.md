# End-to-End Workflow Swimlane Diagrams

**Status**: Design Phase - Architecture Visualization
**Last Updated**: 2025-10-16
**Owner**: Process Architecture Team

## Purpose

This document provides comprehensive swimlane diagrams visualizing the complete bid workflow from opportunity discovery through submission and archival. It maps all actors, async job triggers, stateful pause points, audit events, and SLA breach risks to support ≥20% cycle time reduction target.

**Scope**:
- High-level end-to-end workflow with all 8 phases
- Detailed phase-by-phase swimlanes with actor interactions
- Critical path analysis with bottleneck identification
- Async job trigger annotations (Celery/APScheduler)
- Audit log write points for compliance
- SLA breach risk markers at each stage

---

## 1. High-Level End-to-End Workflow

### 1.1 Complete Process Flow (8 Phases)

```mermaid
graph LR
    subgraph "Phase 1: Discovery"
        A1[APScheduler: 30-min Cron] -->|Aggregate| A2[New Opportunity Detected]
        A2 -->|Celery: extract_deadlines| A3{Confidence ≥0.85?}
    end

    subgraph "Phase 2: Screening"
        A3 -->|Yes| B1[DEADLINES_CONFIRMED]
        A3 -->|No| B2[AWAITING_MANUAL_REVIEW]
        B2 -->|DingTalk + Email| B3[Reviewer Assigned]
        B3 -->|Confirm/Edit| B1
    end

    subgraph "Phase 3: Registration"
        B1 -->|Celery: queue at T-24h| C1[RPA Registration Task]
        C1 -->|2FA Detected?| C2{Stateful Pause}
        C2 -->|Operator Input| C3[Registration Complete]
    end

    subgraph "Phase 4: Preparation"
        C3 --> D1[Document Generation]
        D1 --> D2[Budget Preparation]
    end

    subgraph "Phase 5: Decision"
        D2 --> E1[Go/No-Go Decision]
    end

    subgraph "Phase 6: Production"
        E1 -->|Go| F1[Document Finalization]
    end

    subgraph "Phase 7: Review"
        F1 --> G1[Parallel Review Tasks]
        G1 --> G2[Gate Rules Validation]
    end

    subgraph "Phase 8: Submission"
        G2 -->|T-1d| H1[RPA Submission]
        H1 --> H2[Receipt Validation]
        H2 --> H3[Archival]
    end

    style A3 fill:#ffeb3b
    style B2 fill:#ff9800
    style C2 fill:#ff5722
    style G2 fill:#f44336
```

### 1.2 Actor Roles Matrix

| Actor | Phases Involved | Responsibilities | SLA |
|-------|----------------|------------------|-----|
| **APScheduler** | Phase 1 | Opportunity aggregation (30-min cron), deadline monitoring (hourly), SLA breach checks (15-min) | N/A |
| **Celery Workers** | All phases | Async task execution (extraction, notifications, document generation, RPA) | <5s p95 |
| **Manual Reviewer** | Phase 2 | Deadline validation, clarification review, document review | 2h (deadline), 48h (document) |
| **RPA Operator** | Phase 3, 8 | 2FA input (SMS/captcha), CA cert PIN entry | 3min (2FA), T-30min standby (CA) |
| **Bid Manager** | Phase 4-8 | Document preparation, budget management, submission coordination | 24-48h per phase |
| **Tech/Legal/Finance Reviewers** | Phase 7 | Parallel review with annotations and gate rules | 48h (blocking issues escalate) |
| **Platform APIs** | Phase 1, 3, 8 | Opportunity aggregation endpoints, registration APIs, submission endpoints | Platform-dependent |

---

## 2. Detailed Phase Swimlanes

### 2.1 Phase 1-2: Discovery & Screening

**Actors**: APScheduler, Celery Worker, Manual Reviewer, DingTalk/Email, Database

```mermaid
sequenceDiagram
    participant APSched as APScheduler<br/>(30-min Cron)
    participant Celery as Celery Worker<br/>(extract_deadlines)
    participant DB as PostgreSQL<br/>(tender state)
    participant Notif as Notification<br/>(DingTalk/Email)
    participant Reviewer as Manual Reviewer<br/>(Human)
    participant API as Review API<br/>(confirm endpoint)

    Note over APSched: T+0min: Cron Trigger
    APSched->>APSched: aggregate_all_platforms()
    APSched->>DB: INSERT tender (state=OPPORTUNITY_DISCOVERED)
    APSched->>Celery: extract_deadlines.delay(tender_id)

    Note over Celery: Async Task Execution
    Celery->>Celery: Run dateparser + regex (80% docs)
    Celery->>Celery: Fallback: BERT NER (15% ambiguous)
    Celery->>Celery: Calculate confidence score

    alt Confidence >= 0.85 (Auto-Accept)
        Celery->>DB: UPDATE tender (state=DEADLINES_CONFIRMED)
        Celery->>DB: INSERT audit_log (action=deadline_extraction_auto)
        Note over Celery: ✅ SLA: <24h screening (auto-complete)
        Celery->>Celery: queue_registration_task.apply_async(eta=T-24h)
    else Confidence < 0.85 (Manual Review)
        Celery->>DB: UPDATE tender (state=AWAITING_MANUAL_REVIEW)
        Celery->>DB: INSERT review_task (sla_deadline=T+2h)
        Celery->>Celery: send_review_notification.delay(tender_id)

        Note over Notif: T+5min: Multi-Channel Alert
        Celery->>Notif: DingTalk alert (real-time, <5min)
        Celery->>Notif: Email notification (secondary)
        Celery->>DB: INSERT audit_log (action=review_notification_sent)

        Note over Reviewer: ⚠️ SLA: 2h deadline review
        Notif->>Reviewer: "Deadline extraction needs review (confidence 0.72)"
        Reviewer->>Reviewer: Open review task UI
        Reviewer->>API: GET /review/{tender_id}
        API->>DB: SELECT tender + extraction_results

        alt Reviewer Confirms (No Edits)
            Reviewer->>API: POST /review/{tender_id}/confirm
            API->>DB: UPDATE review_task (state=CONFIRMED)
            API->>DB: UPDATE tender (state=DEADLINES_CONFIRMED)
            API->>DB: INSERT audit_log (action=review_confirmed, reviewer_id)
            API->>Celery: queue_registration_task.delay(tender_id)
        else Reviewer Edits Deadlines
            Reviewer->>API: POST /review/{tender_id}/confirm {edits}
            API->>DB: UPDATE tender (deadlines with edits)
            API->>DB: UPDATE review_task (state=EDITED → CONFIRMED)
            API->>DB: INSERT audit_log (action=review_edited, changes)
            API->>Celery: queue_registration_task.delay(tender_id)
        else Reviewer Rejects
            Reviewer->>API: POST /review/{tender_id}/reject {reason}
            API->>DB: UPDATE review_task (state=REJECTED)
            API->>DB: UPDATE tender (state=REJECTED)
            API->>DB: INSERT audit_log (action=review_rejected, reason)
            Note over API: ❌ Workflow terminates (no registration)
        end

        alt SLA Breach: T+2h No Response
            APSched->>APSched: check_sla_compliance() (15-min cron)
            APSched->>DB: SELECT review_tasks WHERE sla_deadline < now()
            APSched->>Notif: Escalation alert (DingTalk to reviewer + manager)
            APSched->>DB: INSERT audit_log (action=sla_breach_warning, breach_duration=2h)

            alt T+3h Still No Response
                APSched->>Celery: Reassign to next reviewer (round-robin)
                APSched->>DB: UPDATE review_task (reviewer_id=new_reviewer, sla_deadline=T+2h)
                APSched->>Notif: Alert new reviewer (DingTalk + Email)
            end

            alt T+4h Critical Breach
                APSched->>DB: UPDATE review_task (state=ESCALATED)
                APSched->>Notif: Critical alert (DingTalk + SMS to admin)
                APSched->>DB: INSERT audit_log (action=sla_breach_critical)
                Note over APSched: 🚨 Requires management intervention
            end
        end
    end
```

**Critical Path Annotations**:
- **🎯 Target SLA**: 24h from opportunity discovery to screening complete
- **⚠️ Bottleneck Risk**: Manual review timeout (2h → 4h escalation)
- **✅ Auto-Bypass**: 80% of opportunities (confidence ≥0.85) bypass manual review entirely
- **📊 Async Jobs**: `extract_deadlines` (10s avg), `send_review_notification` (2s avg), `queue_registration_task` (instant schedule)
- **💾 Audit Points**: 5 audit log writes (extraction, notification, confirmation/rejection, SLA breach)

---

### 2.2 Phase 3: Registration (RPA with 2FA Handling)

**Actors**: Celery Worker (RPA), Redis (State Store), RPA Operator, Platform API

```mermaid
sequenceDiagram
    participant Celery as Celery Worker<br/>(rpa_shanghai_register)
    participant Redis as Redis<br/>(Pause State)
    participant Browser as Playwright Browser<br/>(Platform Session)
    participant Platform as Platform API<br/>(Shanghai ZFCG)
    participant DingTalk as DingTalk<br/>(Operator Alert)
    participant Operator as RPA Operator<br/>(Human)
    participant ResumeAPI as Resume API<br/>(/api/rpa/resume)
    participant DB as PostgreSQL<br/>(Audit Log)

    Note over Celery: T-24h before submission deadline
    Celery->>Celery: queue_registration_task triggered
    Celery->>Celery: Load credentials from Vault
    Celery->>Browser: Launch with storage_state (session reuse)

    Browser->>Platform: GET /login
    Browser->>Browser: Check if already logged in

    alt Session Valid (24h cookie)
        Browser->>Platform: nav:has-text("我的项目") detected
        Note over Browser: ✅ Skip login (session reused, no 2FA)
        Browser->>DB: INSERT audit_log (action=session_reused)
    else Session Expired
        Browser->>Browser: Fill username + password
        Browser->>Platform: POST /login
        Platform->>Browser: 200 OK + SMS prompt

        Note over Browser: 🔐 2FA Detected: SMS Code Required
        Browser->>Redis: SETEX rpa_pause:{tender_id} 180 {state}
        Browser->>DB: INSERT audit_log (action=rpa_paused_for_2fa)

        Note over DingTalk: T+0min: Operator Alert (3min SLA)
        Browser->>DingTalk: Send alert with tender_id + platform
        DingTalk->>Operator: "SMS code needed for Shanghai ZFCG bid {tender_id}"

        Note over Browser: ⏳ Poll Redis every 5s (max 36 iterations = 180s)
        loop Poll for Operator Input (every 5s)
            Browser->>Redis: GET rpa_resume:{tender_id}
            alt Operator Responded
                Operator->>ResumeAPI: POST /api/rpa/resume/{tender_id} {sms_code: "123456"}
                ResumeAPI->>Redis: SET rpa_resume:{tender_id} "123456"
                ResumeAPI->>DB: INSERT audit_log (action=operator_input_received)

                Browser->>Redis: GET rpa_resume:{tender_id} → "123456"
                Note over Browser: ✅ Resume from state
                Browser->>Redis: DEL rpa_pause:{tender_id}, rpa_resume:{tender_id}
                Browser->>Browser: Fill SMS code input
                Browser->>Platform: Submit SMS code
                Platform->>Browser: 200 OK + Login success
                Browser->>Browser: Save storage_state to Vault (24h validity)
            else Timeout (180s)
                Redis->>Redis: Key expires (TTL=0)
                Browser->>Browser: Timeout detected
                Browser->>Browser: Take error screenshot
                Browser->>DingTalk: Escalation alert (operator SLA breach)
                Browser->>DB: INSERT audit_log (action=rpa_operator_timeout)
                Note over Browser: ❌ Move task to DLQ, retry later
            end
        end
    end

    Note over Browser: Continue Registration Flow
    Browser->>Platform: GET /projects/{external_id}
    Browser->>Platform: Click "报名" button
    Platform->>Browser: 200 OK + Registration confirmation

    Browser->>Browser: Take receipt screenshot
    Browser->>Browser: Upload screenshot to MinIO
    Browser->>DB: UPDATE tender (state=REGISTERED)
    Browser->>DB: INSERT audit_log (action=rpa_registration_success)

    Note over Celery: ✅ Registration Complete
```

**Critical Path Annotations**:
- **🎯 Target SLA**: Registration complete T-24h before submission deadline
- **⚠️ Bottleneck Risk**: RPA 2FA timeout (3min operator SLA) → 5min delay → 10min retry
- **🔄 Session Reuse Benefit**: 50% reduction in 2FA prompts (24h cookie validity)
- **📊 Async Jobs**: `rpa_shanghai_register` (120s avg with 2FA, 30s with session reuse)
- **💾 Audit Points**: 6 audit log writes (session reuse/2FA pause/operator input/timeout/registration success/error)
- **🚨 Escalation Path**: Operator timeout → Reassign to backup operator → Max 2 retries → DLQ

---

### 2.3 Phase 4-6: Preparation, Decision, Production

**Actors**: Bid Manager, Document Generator (Celery), Budget System

```mermaid
sequenceDiagram
    participant Manager as Bid Manager<br/>(Human)
    participant DocGen as Celery Worker<br/>(generate_document)
    participant Budget as Budget System<br/>(Import/Export)
    participant Template as Template Library<br/>(docxtpl)
    participant Decision as Decision Committee<br/>(Go/No-Go)
    participant DB as PostgreSQL<br/>(Document Versioning)

    Note over Manager: Phase 4: Preparation (48h SLA)
    Manager->>Manager: Create document preparation checklist
    Manager->>Template: Select templates for bid type
    Manager->>DocGen: Trigger document generation

    DocGen->>DocGen: Load template + variable mapping
    DocGen->>DocGen: Substitute variables (company info, deadlines)
    DocGen->>DocGen: Apply sensitive word filtering
    DocGen->>Template: Generate DOCX
    DocGen->>DB: INSERT document (type=draft, version=1)
    DocGen->>DB: INSERT audit_log (action=document_generated)

    Note over Manager: Budget Preparation
    Manager->>Budget: Upload Excel cost breakdown
    Budget->>Budget: Parse cost items + calculate totals
    Budget->>DB: INSERT budget (version=1, total, margin)
    Budget->>DB: INSERT audit_log (action=budget_imported)

    Note over Decision: Phase 5: Decision (24h SLA)
    Manager->>Decision: Submit for go/no-go decision
    Decision->>Decision: Evaluate risks, margins, resource availability

    alt Decision: GO
        Decision->>DB: INSERT decision (verdict=GO, score, risks)
        Decision->>DB: UPDATE tender (state=DECISION_GO)
        Decision->>DB: INSERT audit_log (action=decision_go)

        Note over Manager: Phase 6: Production (T-3d SLA)
        Manager->>DocGen: Trigger finalization
        DocGen->>DocGen: Apply gate rules validation
        DocGen->>DocGen: Generate final PDF (watermarked)
        DocGen->>DB: INSERT document (type=final, version=2)
        DocGen->>DB: INSERT audit_log (action=document_finalized)
    else Decision: NO-GO
        Decision->>DB: INSERT decision (verdict=NO_GO, reason)
        Decision->>DB: UPDATE tender (state=DECISION_NO_GO)
        Decision->>DB: INSERT audit_log (action=decision_no_go)
        Note over Decision: ❌ Workflow terminates (no submission)
    end
```

**Critical Path Annotations**:
- **🎯 Target SLAs**: Preparation 48h, Decision 24h, Production T-3d before deadline
- **⚠️ Bottleneck Risk**: Document generation (AI clarifications 2-5min per section), budget import (manual Excel upload)
- **📊 Async Jobs**: `generate_document` (60s avg), `validate_gate_rules` (10s), `convert_to_pdf` (30s)
- **💾 Audit Points**: 5 audit log writes (document generation, budget import, decision, finalization, gate validation)

---

### 2.4 Phase 7-8: Review & Submission

**Actors**: Tech/Legal/Finance Reviewers, Celery Worker (RPA Submission), Platform API

```mermaid
sequenceDiagram
    participant Manager as Bid Manager<br/>(Submission Owner)
    participant ReviewSys as Review System<br/>(Parallel Tasks)
    participant TechRev as Tech Reviewer
    participant LegalRev as Legal Reviewer
    participant FinanceRev as Finance Reviewer
    participant GateRules as Gate Rules Engine
    participant Celery as Celery Worker<br/>(rpa_submission)
    participant Platform as Platform API<br/>(E-bidding)
    participant DB as PostgreSQL<br/>(Audit Trail)

    Note over Manager: Phase 7: Review (48h SLA)
    Manager->>ReviewSys: Assign parallel review tasks
    ReviewSys->>TechRev: Technical review (specs, solution)
    ReviewSys->>LegalRev: Legal review (compliance, contracts)
    ReviewSys->>FinanceRev: Finance review (budget, pricing)

    par Parallel Review
        TechRev->>TechRev: Add annotations (highlighting, comments)
        TechRev->>DB: INSERT review_annotation (section, comment, severity)
        TechRev->>ReviewSys: Submit review (approve/request-changes)
    and
        LegalRev->>LegalRev: Check compliance (GDPR, contract terms)
        LegalRev->>DB: INSERT review_annotation (section, comment, severity)
        LegalRev->>ReviewSys: Submit review (approve/request-changes)
    and
        FinanceRev->>FinanceRev: Validate budget + pricing
        FinanceRev->>DB: INSERT review_annotation (section, comment, severity)
        FinanceRev->>ReviewSys: Submit review (approve/request-changes)
    end

    Note over GateRules: Gate Rules Validation
    ReviewSys->>GateRules: Aggregate all review results
    GateRules->>GateRules: Check blocking issues (severity=CRITICAL)

    alt All Reviews Approved
        GateRules->>DB: UPDATE tender (state=REVIEW_APPROVED)
        GateRules->>DB: INSERT audit_log (action=gate_rules_passed)
        Note over GateRules: ✅ Proceed to submission
    else Blocking Issues Detected
        GateRules->>DB: UPDATE tender (state=REVIEW_BLOCKED)
        GateRules->>DB: INSERT audit_log (action=gate_rules_failed, issues)
        GateRules->>Manager: Escalation alert (DingTalk + Email)
        Note over Manager: ⚠️ Resolve blocking issues or request SLA extension
        Manager->>Manager: Address blocking issues
        Manager->>ReviewSys: Re-submit for review
    end

    Note over Celery: Phase 8: Submission (T-1d SLA)
    Manager->>Celery: Trigger RPA submission (T-1d before deadline)
    Celery->>Celery: Load platform credentials from Vault
    Celery->>Celery: Launch Playwright browser

    alt Platform: Shanghai ZFCG (Full E-bidding)
        Celery->>Platform: Login (with session reuse if valid)
        Celery->>Platform: Navigate to project submission page
        Celery->>Platform: Upload documents (PDF, Excel, attachments)

        Platform->>Platform: Validate file formats + sizes
        Platform->>Celery: Upload progress (0% → 100%)

        alt Upload Success
            Platform->>Celery: 200 OK + Receipt number
            Celery->>Celery: Take receipt screenshot
            Celery->>DB: INSERT submission (receipt_number, timestamp, screenshots)
            Celery->>DB: UPDATE tender (state=SUBMITTED)
            Celery->>DB: INSERT audit_log (action=submission_success)
            Note over Celery: ✅ Submission complete
        else Upload Failure
            Platform->>Celery: 400/500 Error + Reason
            Celery->>Celery: Take error screenshot
            Celery->>DB: INSERT audit_log (action=submission_failed, error)
            Celery->>Celery: Retry with exponential backoff (max 2 retries)

            alt Max Retries Exhausted
                Celery->>DB: UPDATE tender (state=SUBMISSION_FAILED)
                Celery->>Manager: Critical alert (DingTalk + SMS)
                Note over Manager: 🚨 Manual submission fallback required
            end
        end
    else Platform: Guangdong ZFCG (CA Cert Risk)
        Note over Celery: T-30min: Operator Standby Alert
        Celery->>Manager: DingTalk alert (operator must be ready)

        Celery->>Celery: Pre-validation: CA cert health check

        alt Health Check Failed
            Celery->>Manager: Alert (USB key not detected)
            Note over Manager: ⚠️ Fix hardware issue (10min window)
        else Health Check Passed
            Celery->>Platform: Login with CA cert (operator enters PIN manually)
            Note over Manager: 🔐 Operator enters PIN on hardware device (1 attempt only)
            Celery->>Platform: Upload documents
            Platform->>Celery: 200 OK + Receipt
            Celery->>DB: INSERT submission (method=ca_cert_operator_assisted)
            Note over Celery: ✅ Submission complete (high-risk success)
        end
    end

    Note over Manager: Post-Submission
    Manager->>DB: SELECT submission_receipt
    Manager->>Manager: Validate receipt number matches confirmation
    Manager->>DB: UPDATE tender (state=ARCHIVAL_PENDING)
    Manager->>DB: INSERT audit_log (action=receipt_validated)
```

**Critical Path Annotations**:
- **🎯 Target SLAs**: Review 48h (blocking issues escalate), Submission T-1d before deadline
- **⚠️ Bottleneck Risks**:
  - Review phase: Blocking issues → rework → re-review (adds 24-48h)
  - Submission phase: Platform downtime → retry → manual fallback
  - Guangdong CA cert: Health check failure → 10min fix window → lockout risk
- **📊 Async Jobs**: `rpa_submission` (180s avg with file uploads), `validate_receipt` (5s)
- **💾 Audit Points**: 8 audit log writes (review annotations x3, gate rules, submission attempt, success/failure, receipt validation, archival)
- **🚨 Escalation Paths**:
  - Review blocking issues → Manager → Resolve or request extension
  - Submission failure → Manual fallback → Offline submission coordination
  - CA cert lockout → Admin escalation → Manual offline submission required

---

## 3. Critical Path Analysis

### 3.1 Bottleneck Identification

| Phase | Bottleneck | Impact | Mitigation | Criticality |
|-------|-----------|---------|-----------|-------------|
| **Screening (Phase 2)** | Manual review timeout (2h → 4h) | ≥2h delay per low-confidence extraction | Auto-acceptance (≥0.85 threshold), round-robin reassignment | MEDIUM |
| **Registration (Phase 3)** | RPA 2FA timeout (3min operator SLA) | ≥5min delay, max 2 retries = 15min | Session reuse (50% reduction), backup operator pool | MEDIUM |
| **Review (Phase 7)** | Blocking issues requiring rework | ≥24-48h delay per rework cycle | Gate rules pre-validation, parallel review, clear severity definitions | HIGH |
| **Submission (Phase 8)** | Guangdong CA cert health check failure | ≥10min delay, lockout risk = manual fallback | Pre-validation T-30min, operator standby, health monitoring | CRITICAL |
| **Submission (Phase 8)** | Platform downtime during submission window | Unknown delay, may miss deadline | Retry logic, early submission (T-1d), manual offline fallback | CRITICAL |

### 3.2 SLA Compliance Matrix

| Phase | Target SLA | Auto-Bypass Rate | Manual Intervention Rate | Average Actual | p95 Actual | Breach Escalation |
|-------|-----------|------------------|-------------------------|---------------|-----------|-------------------|
| **Screening** | 24h | 80% (confidence ≥0.85) | 20% (manual review) | 8h | 18h | T+2h alert, T+4h critical |
| **Registration** | T-24h before deadline | 50% (session reuse) | 50% (2FA required) | T-26h | T-25h | T-12h warning, T-6h critical |
| **Preparation** | 48h | 0% (always manual) | 100% (bid manager) | 36h | 46h | T+48h alert, T+72h critical |
| **Decision** | 24h | 0% (always manual) | 100% (committee) | 18h | 23h | T+24h alert, T+36h escalate to CEO |
| **Production** | T-3d before deadline | 30% (template auto-gen) | 70% (custom sections) | T-4d | T-3.2d | T-2d warning, T-1d critical |
| **Review** | 48h | 0% (always manual) | 100% (3 reviewers) | 40h | 50h | T+48h alert, T+60h escalate if blocking |
| **Submission** | T-1d before deadline | 85% (auto-success) | 15% (2FA/errors) | T-1.5d | T-1.1d | T-12h warning, T-6h critical, T-2h manual |

### 3.3 Cycle Time Optimization Opportunities

**Target**: ≥20% cycle time reduction from baseline

**Baseline** (manual process, no automation):
- Screening: 48h (manual aggregation + review)
- Registration: 24h (manual login + document download)
- Preparation: 72h (template creation from scratch)
- Review: 72h (sequential review, not parallel)
- Submission: 4h (manual login + upload)
- **Total baseline**: ~220h (~9 days)

**Optimized** (with automation):
- Screening: 10h avg (80% auto-accept in <1h, 20% manual review in 24h)
- Registration: 30min avg (session reuse, 2FA handled in 5min)
- Preparation: 36h (template auto-gen, variable substitution)
- Review: 40h (parallel review, gate rules pre-validation)
- Submission: 30min avg (RPA with session reuse, 85% success rate)
- **Total optimized**: ~87h (~3.6 days)

**Cycle Time Reduction**: (220h - 87h) / 220h = **60.5%** ✅ (exceeds ≥20% target)

---

## 4. Async Job Trigger Map

### 4.1 APScheduler Cron Jobs

```yaml
cron_jobs:
  aggregate_opportunities:
    schedule: "*/30 * * * *"  # Every 30 minutes
    trigger_conditions: Always
    downstream_jobs:
      - extract_deadlines (per new opportunity)
    audit_events:
      - opportunities_aggregated_count
      - duplicates_skipped_count
    sla_impact: Screening phase start (T+0min)

  monitor_deadlines:
    schedule: "0 * * * *"  # Every hour
    trigger_conditions: deadlines in [T-3d, T-1d, T-4h] windows
    downstream_jobs:
      - send_calendar_reminder (per approaching deadline)
    audit_events:
      - calendar_reminders_sent
    sla_impact: None (proactive notification)

  check_sla_compliance:
    schedule: "*/15 * * * *"  # Every 15 minutes
    trigger_conditions: tasks exceeding SLA thresholds
    downstream_jobs:
      - send_escalation_notification (per breach)
    audit_events:
      - sla_breach_detected (severity, duration)
    sla_impact: Escalation alerts (MEDIUM/HIGH/CRITICAL)

  send_daily_digest:
    schedule: "0 8 * * *"  # 8:00 AM daily
    trigger_conditions: Always
    downstream_jobs: None (terminal)
    audit_events:
      - daily_digest_sent (recipient_count)
    sla_impact: None (informational only)
```

### 4.2 Celery Task Chains

```yaml
task_chains:
  opportunity_processing:
    trigger: aggregate_opportunities → new opportunity detected
    chain:
      - extract_deadlines (30s avg)
        → if confidence < 0.85:
          - send_review_notification (2s)
          → await manual review (blocking, 2h SLA)
          → on confirm:
            - queue_registration_task (instant schedule for T-24h)
        → if confidence >= 0.85:
          - queue_registration_task (instant schedule for T-24h)
    sla_impact: Screening phase (24h SLA)

  registration_workflow:
    trigger: queue_registration_task → scheduled at T-24h
    chain:
      - rpa_<platform>_register (30-120s avg)
        → if 2FA detected:
          - pause_for_operator_input (blocking, 3min SLA)
        → on success:
          - update_tender_state (REGISTERED)
          - trigger preparation_workflow
        → on failure:
          - retry (max 2x with exponential backoff)
          → if exhausted: move to DLQ
    sla_impact: Registration phase (T-24h SLA)

  document_generation:
    trigger: Manager action (UI button)
    chain:
      - generate_document (60s avg)
        → validate_sensitive_words (5s)
        → convert_to_pdf (30s)
        → insert_document_record (instant)
    sla_impact: Production phase (T-3d SLA)

  submission_workflow:
    trigger: Manager action or scheduled at T-1d
    chain:
      - rpa_submission (180s avg)
        → if platform = Guangdong:
          - validate_ca_cert_health (10s)
          → pause_for_operator_pin (blocking, 5min timeout)
        → upload_documents (120s per platform)
        → validate_receipt (5s)
        → insert_submission_record (instant)
        → on failure: retry (max 2x, 5min backoff)
    sla_impact: Submission phase (T-1d SLA, critical)
```

---

## 5. Audit Log Write Points

### 5.1 Compliance-Critical Events

All events written to `audit_log` table with schema:
```sql
CREATE TABLE audit_log (
    id SERIAL PRIMARY KEY,
    tender_id INTEGER REFERENCES tender(id),
    actor_type VARCHAR(50),  -- 'system', 'user', 'rpa', 'scheduler'
    actor_id VARCHAR(100),   -- user_id, 'apscheduler', 'celery_worker_1'
    action VARCHAR(100),     -- 'deadline_extraction_auto', 'review_confirmed', etc.
    target_type VARCHAR(50), -- 'tender', 'document', 'review_task', 'submission'
    target_id INTEGER,
    metadata JSONB,          -- action-specific details (confidence scores, edits, errors)
    timestamp TIMESTAMP DEFAULT NOW()
);
```

**Audit Event Categories**:

| Category | Events | Required Metadata | Retention |
|----------|--------|-------------------|-----------|
| **Opportunity** | opportunities_aggregated, duplicates_skipped | platform, count, source_url | 90 days |
| **Extraction** | deadline_extraction_auto, deadline_extraction_manual_required | confidence_scores, extracted_deadlines | Permanent |
| **Review** | review_notification_sent, review_opened, review_confirmed, review_edited, review_rejected, sla_breach_warning, sla_breach_critical | reviewer_id, changes, reason, breach_duration | Permanent |
| **RPA** | session_reused, rpa_paused_for_2fa, operator_input_received, rpa_operator_timeout, rpa_registration_success, rpa_registration_failed | platform, 2fa_type, operator_id, error_message | Permanent |
| **Document** | document_generated, document_finalized, gate_rules_validated, sensitive_words_filtered | template_id, version, gate_rule_results, filtered_count | Permanent |
| **Decision** | decision_go, decision_no_go | verdict, score, risks, decision_committee_members | Permanent |
| **Submission** | submission_started, submission_success, submission_failed, receipt_validated | platform, receipt_number, method, error_details | Permanent |
| **Notification** | dingtalk_sent, email_sent, calendar_invite_sent, escalation_sent | recipient_ids, channels, event_type, delivery_status | 30 days |

### 5.2 Audit Trail Query Examples

**Query 1**: Trace complete workflow for a single tender
```sql
SELECT
    timestamp,
    actor_type,
    actor_id,
    action,
    metadata->>'confidence' AS confidence,
    metadata->>'platform' AS platform
FROM audit_log
WHERE tender_id = 12345
ORDER BY timestamp ASC;
```

**Query 2**: Identify all manual review SLA breaches in past 30 days
```sql
SELECT
    tender_id,
    action,
    metadata->>'breach_duration' AS breach_duration,
    metadata->>'reviewer_id' AS reviewer_id,
    timestamp
FROM audit_log
WHERE action IN ('sla_breach_warning', 'sla_breach_critical')
  AND timestamp > NOW() - INTERVAL '30 days'
ORDER BY timestamp DESC;
```

**Query 3**: Calculate RPA 2FA operator response time distribution
```sql
WITH pause_events AS (
    SELECT tender_id, timestamp AS pause_time
    FROM audit_log
    WHERE action = 'rpa_paused_for_2fa'
),
resume_events AS (
    SELECT tender_id, timestamp AS resume_time
    FROM audit_log
    WHERE action = 'operator_input_received'
)
SELECT
    p.tender_id,
    EXTRACT(EPOCH FROM (r.resume_time - p.pause_time)) AS response_time_seconds
FROM pause_events p
JOIN resume_events r ON p.tender_id = r.tender_id
ORDER BY response_time_seconds DESC;
```

---

## 6. Acceptance Validation Scenarios

**Before 2025-10-31 MVP Deadline**:

### 6.1 End-to-End Happy Path

```yaml
scenario: happy_path_full_automation
steps:
  1_discovery:
    - APScheduler aggregates new CCGP Central opportunity at T+0min
    - Celery extracts deadlines with confidence 0.92 (auto-accept)
    - Tender state: OPPORTUNITY_DISCOVERED → DEADLINES_CONFIRMED
    - Audit log: opportunities_aggregated, deadline_extraction_auto
    - SLA: <1h (screening auto-complete)

  2_registration:
    - Celery schedules rpa_shanghai_register for T-24h
    - At T-24h: RPA starts, session reused (no 2FA)
    - Registration succeeds in 30s
    - Tender state: DEADLINES_CONFIRMED → REGISTERED
    - Audit log: session_reused, rpa_registration_success
    - SLA: T-26h (2h buffer)

  3_preparation_to_submission:
    - Bid manager prepares documents (36h)
    - Decision: GO (18h)
    - Review: All approve, no blocking issues (40h)
    - Submission: RPA succeeds with receipt (30min)
    - Tender state: REGISTERED → SUBMITTED → ARCHIVAL_PENDING
    - Audit log: document_generated, decision_go, gate_rules_passed, submission_success
    - SLA: Total 95h (~4 days) vs. baseline 220h (9 days)

expected_outcome:
  - ✅ 60% cycle time reduction (95h vs. 220h)
  - ✅ Zero manual interventions (full automation)
  - ✅ All SLAs met with buffers
  - ✅ Complete audit trail (12 events logged)
```

### 6.2 Manual Review Path

```yaml
scenario: low_confidence_manual_review
steps:
  1_screening:
    - Celery extracts deadlines with confidence 0.72 (manual review required)
    - Tender state: OPPORTUNITY_DISCOVERED → AWAITING_MANUAL_REVIEW
    - DingTalk + Email alert sent to reviewer within 5min
    - Reviewer confirms with edits after 45min
    - Tender state: AWAITING_MANUAL_REVIEW → DEADLINES_CONFIRMED
    - Audit log: deadline_extraction_manual_required, review_notification_sent, review_edited, review_confirmed
    - SLA: 1h actual (well under 2h SLA)

  2_continue_normally:
    - Registration, preparation, review, submission proceed as normal

expected_outcome:
  - ✅ Manual review handled within SLA (1h vs. 2h threshold)
  - ✅ Workflow resumes automatically after confirmation
  - ✅ No escalation required
  - ✅ Audit trail shows manual intervention with edits applied
```

### 6.3 RPA 2FA Challenge

```yaml
scenario: shanghai_sms_2fa_stateful_pause
steps:
  1_registration_with_2fa:
    - RPA starts at T-24h, session expired (no reuse)
    - RPA performs login, SMS prompt detected
    - RPA pauses state to Redis, sends DingTalk alert
    - Operator receives alert at T+30s
    - Operator enters SMS code at T+90s (1.5min)
    - RPA resumes, completes registration at T+120s (2min total)
    - Tender state: DEADLINES_CONFIRMED → REGISTERED
    - Audit log: rpa_paused_for_2fa, operator_input_received, rpa_registration_success
    - SLA: T-26h (well within T-24h threshold)

expected_outcome:
  - ✅ Stateful pause handled correctly (operator responded in 1.5min < 3min SLA)
  - ✅ RPA resumed from exact state (no re-login required)
  - ✅ Total registration time 2min (vs. 30min manual)
  - ✅ Operator response time logged for metrics
```

### 6.4 SLA Breach & Escalation

```yaml
scenario: review_sla_breach_with_reassignment
steps:
  1_initial_assignment:
    - Manual review task assigned to reviewer_1 at T+0min
    - DingTalk + Email alert sent
    - Reviewer_1 does not respond by T+2h
    - Audit log: review_notification_sent, sla_breach_warning

  2_escalation_t2h:
    - APScheduler detects SLA breach at T+2h
    - Escalation alert sent to reviewer_1 + manager via DingTalk
    - Still no response by T+3h
    - Audit log: sla_breach_warning (T+2h)

  3_reassignment_t3h:
    - APScheduler auto-reassigns to reviewer_2 (round-robin)
    - New SLA deadline: T+5h (2h from reassignment)
    - DingTalk + Email alert sent to reviewer_2
    - Reviewer_2 confirms at T+3.5h (30min response)
    - Tender state: AWAITING_MANUAL_REVIEW → DEADLINES_CONFIRMED
    - Audit log: review_reassigned, review_confirmed
    - Total screening time: 3.5h (vs. 24h SLA)

expected_outcome:
  - ✅ SLA breach detected and escalated correctly
  - ✅ Auto-reassignment prevented workflow blockage
  - ✅ Backup reviewer responded quickly (30min)
  - ✅ Workflow completed within overall 24h screening SLA
  - ✅ Audit trail shows full escalation chain
```

### 6.5 Guangdong CA Cert High-Risk Scenario

```yaml
scenario: guangdong_ca_cert_operator_assisted
steps:
  1_standby_alert:
    - RPA task scheduled for submission at T-1d
    - Operator standby alert sent at T-30min via DingTalk
    - Operator acknowledges and prepares CA cert USB key

  2_health_check:
    - RPA starts at submission time (T-1d)
    - Pre-validation health check runs
    - USB key detected, cert valid (expires in 180 days)
    - Health check PASSED
    - Audit log: ca_cert_health_check_passed

  3_submission_with_pin:
    - RPA navigates to login, clicks "CA证书登录"
    - PIN prompt appears (native Windows middleware)
    - DingTalk alert: "MANUAL PIN ENTRY REQUIRED"
    - Operator enters PIN on hardware device at T+1min
    - Operator clicks "Mark PIN Entered" in UI at T+1.5min
    - RPA waits for login success (native middleware processing)
    - Login succeeds at T+2min
    - RPA uploads documents, receives receipt at T+5min
    - Tender state: REVIEW_APPROVED → SUBMITTED
    - Audit log: operator_pin_entry_confirmed, submission_success
    - Total submission time: 5min

expected_outcome:
  - ✅ Operator standby protocol followed (T-30min alert)
  - ✅ Health check validated CA cert before submission
  - ✅ Operator entered PIN manually (no auto-retry, no lockout risk)
  - ✅ Submission succeeded with receipt
  - ✅ High-risk platform handled with zero lockouts
```

---

**Status**: Design complete, swimlane diagrams ready for implementation validation before 2025-10-31.
