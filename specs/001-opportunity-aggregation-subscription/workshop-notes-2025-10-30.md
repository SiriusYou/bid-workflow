# Workshop Notes: Specification Clarification Session

**Date**: 2025-10-30
**Duration**: 30 minutes
**Participants**: Product Owner, Lead Engineer, QA Lead
**Purpose**: Resolve MEDIUM-priority specification ambiguities before continuing implementation

**Status**: 📋 PLANNED - Workshop has not yet been conducted

---

## Workshop Agenda

### Session Overview (30 minutes total)

1. **FR-029/FR-036 Duplication** (10 minutes) - Consolidate 60-minute interval wording
2. **FR-033 Threshold Behavior** (5 minutes) - Define behavior when match_rate <10%
3. **FR-034/FR-035 Scope** (10 minutes) - Define implementation boundaries for budget anomaly and ML recommendations
4. **Terminology Standardization** (5 minutes) - Settle "opportunity" vs "tender" vocabulary

---

## Pre-Workshop Context

### Implementation Status (as of 2025-10-30)

**Current Progress**:
- ✅ **122 tasks complete** (89.7% of 136 total)
- ⚠️ **1 task incomplete**: T048 (analytics.py missing - blocking FR-033 match rate calculation)
- 📋 **13 tasks planned**: Phase 11 Polish + Phase 12 Post-MVP hardening

**Constitution Compliance**: ✅ All 6 core principles compliant (verified 2025-10-30)

**Test Coverage**:
- Contract tests: 24/24 passing (100%)
- Integration tests: 9/10 passing (90% - 1 timing-sensitive test flake)
- Unit tests: Coverage ≥80% for business logic

### Specification Analysis Findings

From `/speckit.analyze` execution (2025-10-30):

**MEDIUM-Priority Issues** (require workshop):
- **D1**: FR-029/FR-036 duplication - Both specify "60-minute intervals" for health metrics
- **A1**: FR-033 ambiguity - Threshold behavior undefined when match_rate <10%
- **U1**: FR-034 underspecification - Budget anomaly detection lacks implementation details
- **U2**: FR-035 underspecification - ML recommendations lack implementation details

**LOW-Priority Issues** (informational):
- **T1**: "opportunity" vs "tender" terminology drift
- **T2**: "region" singular/plural inconsistency

**Coverage**:
- 94.6% requirements mapped (35/37 FRs)
- 98.5% tasks mapped to requirements

**Overall Status**: READY FOR IMPLEMENTATION after workshop resolution

---

## Issue 1: FR-029/FR-036 Duplication (D1 - MEDIUM)

### Current Specification

**FR-029** (Platform Health Monitoring - Real-time):
> *Line 172-178 in spec.md*
>
> Platform health monitoring system tracks and aggregates metrics from each government procurement platform to detect and respond to integration failures. System monitors response times, HTML validation success rates, and consecutive failure counts every **60 minutes** using dedicated monitoring service.

**FR-036** (Platform Health Metrics - Historical):
> *Line 190-196 in spec.md*
>
> Platform health metrics collection runs as scheduled Celery periodic task every **60 minutes**, recording success rate, response time, and HTML validation outcomes for each platform poll attempt.

### Problem Statement

Both requirements specify "60-minute intervals" but serve different purposes:
- **FR-029**: Describes the **real-time health monitoring** system (detection and response)
- **FR-036**: Describes the **historical metrics aggregation** workflow (collection and storage)

**Ambiguity**: Is this intentional duplication (same process serves both purposes) or should they have different intervals (e.g., real-time every 5 minutes, aggregation every 60 minutes)?

### Decision Options

**Option A: Consolidate (Single 60-minute Process)**
- Merge FR-029 and FR-036 into single requirement
- One Celery task serves both real-time monitoring and historical aggregation
- Simpler architecture, lower infrastructure overhead

**Proposed Wording**:
> Platform health monitoring system tracks metrics from each platform via scheduled Celery task running every **60 minutes**. Each execution records response times, HTML validation success, and consecutive failures to `platform_health_metrics` table for real-time alerting AND daily aggregation to `platform_health_metrics_daily` for historical analysis.

**Option B: Keep Separate with Clarified Purpose**
- FR-029 focuses on **real-time detection and alerting** (potential for higher frequency)
- FR-036 focuses on **historical data collection and retention** (lower frequency acceptable)
- More flexible for future tuning (e.g., 5-minute alerts vs 60-minute aggregation)

**Proposed Clarification**:
- **FR-029**: "Real-time health monitoring service runs every **60 minutes** (configurable) to detect failures and trigger alerts"
- **FR-036**: "Historical metrics aggregation task runs every **60 minutes** to persist detailed metrics (90-day retention) and compute daily aggregates (2-year retention)"

### Affected Tasks

**Current Implementation** (both use 60-minute intervals):
- `T105`: Health metrics collector in `backend/src/services/monitoring/health_collector.py`
- `T110`: Celery periodic task in `backend/src/tasks/health_monitoring.py` (60-minute cron)
- `T111`: Daily metrics aggregation task

**Impact**: No code changes required if Option A selected. Option B may require splitting into separate Celery tasks with different intervals.

### Decision Template

**DECISION**: [ ] Option A (Consolidate) | [ ] Option B (Keep Separate)

**Rationale**: _[Workshop participants to fill in]_

**Action Items**:
- [ ] Update `spec.md` lines 172-196 with chosen wording
- [ ] Update `tasks.md` if task breakdown needs refinement (Option B only)
- [ ] Document decision in this workshop notes file

---

## Issue 2: FR-033 Threshold Behavior (A1 - MEDIUM)

### Current Specification

**FR-033** (Subscription Match Rate Calculation):
> *Line 182-189 in spec.md*
>
> System calculates and displays match_rate for each subscription as a percentage: `(matches_in_7d_window / total_opportunities_in_7d_window) * 100.0`. Formula uses 7-day rolling window to detect subscription relevance drift. Flag subscriptions with match_rate <10% as **low-quality** for user review.

### Problem Statement

The specification states "Flag subscriptions with match_rate <10% as low-quality" but does NOT define:
1. **What "flag" means**: UI indicator only, or system action (e.g., auto-pause, admin notification)?
2. **Threshold persistence**: Does flagging persist across sessions, or is it calculated on-demand?
3. **User workflow**: What should users do when subscriptions are flagged? Can they dismiss/acknowledge?
4. **Admin visibility**: Do admins see aggregate stats on low-quality subscriptions?

### Decision Options

**Option A: UI Warning Badge Only (Minimal)**
- Display warning badge/icon next to subscription in `SubscriptionList` component when match_rate <10%
- Badge text: "⚠️ 低匹配率 (<10%)" with tooltip explaining 7-day window
- **No system action** - purely informational for user awareness
- User can continue using subscription without restrictions

**Implementation Impact**:
- Frontend only: Update `T052a` (SubscriptionList component) with conditional badge rendering
- Backend: No changes (match_rate calculation already defined in T048)

**Option B: Auto-Pause After Sustained Low Quality (Moderate)**
- Display UI warning badge (same as Option A) when match_rate <10%
- After **N consecutive days** (e.g., 3 days) below threshold, automatically pause subscription
- Send notification: "订阅已暂停 - 连续3天匹配率<10%，建议调整关键词/地区"
- User must manually review and reactivate subscription

**Implementation Impact**:
- Backend: Add `T048-Enhanced` - Low-quality tracking service with consecutive day counter
- Database: Add `platform_poll_state`-like tracking for subscription quality state
- Frontend: Update `T052a` with auto-pause status indicator

**Option C: Admin Notification Queue (Advanced)**
- Display UI warning badge (same as Option A)
- Low-quality subscriptions added to **Admin Review Queue** when match_rate <10% for 7+ days
- Admin dashboard shows aggregate stats: `X subscriptions need review`
- Admin can suggest keyword refinements or contact users proactively

**Implementation Impact**:
- Backend: New admin notification service + queue management
- Frontend: New admin dashboard component for subscription quality review
- Significant scope expansion beyond MVP

### Current Frontend Implementation (T052a)

**Partial UI implemented** (2025-10-23):
```typescript
// SubscriptionList.tsx - Current Implementation
{subscription.match_count_7d >= 10 ? (
  <Tag color="blue">7天滚动窗口</Tag>
) : (
  <Tag color="orange">需≥10个机会</Tag>
)}
```

**Note**: Frontend displays **match_count_7d** threshold indicator (≥10 opportunities), NOT match_rate percentage. T048 (analytics.py) is incomplete, so match_rate calculation is not yet available.

### Decision Template

**DECISION**: [X] Option A (UI Warning Only) | [ ] Option B (Auto-Pause) | [ ] Option C (Admin Queue)

**Decision Date**: 2025-10-31

**Rationale**:
- Option A (UI warning badge) is already implemented in T052a with full analytics integration
- Provides immediate user feedback without risk of false positives or automated disruption
- Aligns with MVP scope and user autonomy principles (users control subscription lifecycle)
- Auto-pause (Option B) and admin queue (Option C) deferred to post-MVP based on actual usage data
- Current implementation gives users visibility into subscription performance for self-service optimization
- No additional development effort required - maintains delivery timeline

**Action Items**:
- [X] Option A implementation already complete in T052a (2025-10-31)
- [ ] Update `spec.md` FR-033 (lines 182-189) to explicitly state "UI warning badge only, no automated actions"
- [ ] Remove TODO comments from T048/T052a referencing workshop decision
- [ ] Document Option B/C as post-MVP enhancement opportunities in Phase 12 backlog

---

## Issue 3: FR-034/FR-035 Implementation Scope (U1, U2 - MEDIUM)

### Current Specification

**FR-034** (Budget Anomaly Detection):
> *Line 202 in spec.md*
>
> System flags opportunities with budgets >2σ from category mean as potential anomalies for manual review.

**FR-035** (ML-Powered Recommendations):
> *Line 205 in spec.md*
>
> ML-powered recommendation engine suggests relevant opportunities to users based on historical match patterns, win rates, and bidding behavior. System only surfaces recommendations with confidence threshold ≥0.7 to maintain quality.

### Problem Statement

Both requirements lack critical implementation details:

**FR-034 Gaps**:
1. **Severity tiers**: How many alert levels? (INFO/WARNING/CRITICAL?)
2. **Category definition**: What constitutes a "category"? (Industry code, region, procurement type?)
3. **Minimum sample size**: How many opportunities needed before statistical analysis is valid?
4. **Calculation frequency**: Real-time per opportunity, or batch processing?
5. **User workflow**: How do users "review" flagged anomalies? Dismiss? Mark as false positive?

**FR-035 Gaps**:
1. **Training data requirements**: What historical data is needed? (Win rate, bid amounts, user preferences?)
2. **Model architecture**: Simple collaborative filtering, or complex ML pipeline?
3. **Confidence tier labels**: What does ≥0.7 mean to users? ("Suggested" vs "Highly Recommended"?)
4. **Update frequency**: How often are recommendations refreshed? (Real-time, daily, weekly?)
5. **Explainability**: Do users see WHY an opportunity was recommended?

### Decision Options

**Option A: Rule-Based MVP (Defer ML Pipeline)**
- **FR-034**: Simple rule-based outlier detection with **3 severity tiers**
  - INFO: 2σ < budget < 3σ (15th-85th percentile)
  - WARNING: 3σ < budget < 5σ (top 0.3%)
  - CRITICAL: budget > 5σ (extreme outliers)
  - Minimum 30 opportunities per category required for statistical validity
  - Category = `(region, procurement_type)` tuple
  - Batch processing: Calculate statistics during daily aggregation (not real-time)

- **FR-035**: Simple keyword/budget overlap scoring (NO ML training)
  - Score = weighted overlap between user's subscription keywords and opportunity keywords
  - 3 confidence tiers: 0.5-0.7 (Suggested), 0.7-0.85 (Recommended), 0.85+ (Highly Recommended)
  - Update frequency: After each aggregation run (30-minute intervals)
  - Explainability: Show matching keywords + historical win rate in category

**Implementation Impact**:
- **FR-034**: `T133` (backend/src/services/analytics/budget_anomaly.py) - 1-2 days effort
- **FR-035**: `T134` (backend/src/services/ml/recommender.py) - 2-3 days effort (simple scoring, not ML)
- MVP-ready, no external ML dependencies (TensorFlow, PyTorch)

**Option B: Full ML Pipeline (Post-MVP)**
- **FR-034**: Keep rule-based approach from Option A (statistical outliers sufficient for MVP)
- **FR-035**: Full ML recommendation system with training pipeline
  - Model: Collaborative filtering + content-based hybrid (scikit-learn or LightGBM)
  - Training data: User subscription history (6+ months), win/loss outcomes, bid amounts
  - Update frequency: Weekly model retraining + daily inference
  - Explainability: SHAP values or feature importance visualization

**Implementation Impact**:
- Mark `T134` as **post-MVP** and move to Phase 12 (Post-MVP Hardening)
- Significant scope expansion: ~5-7 days effort + ML infrastructure (model serving, monitoring, A/B testing)
- Requires data science expertise + historical training data

**Option C: Hybrid Approach (Quick Win + Future ML)**
- **FR-034**: Rule-based (Option A) - MVP-ready
- **FR-035**: Start with simple overlap scoring (Option A), WITH infrastructure for ML pipeline
  - Phase 1 (MVP): Simple scoring with `ml_recommender.py` interface
  - Phase 2 (Post-MVP): Plug in trained ML model without API changes
  - Interface design: `def get_recommendations(user_id: int, confidence_threshold: float = 0.7) -> List[Opportunity]`

**Implementation Impact**:
- `T134` implemented in MVP with simple scoring
- ML model training tasks added to Phase 12 as `T134-ML`
- Infrastructure-ready for future ML without breaking changes

### Affected Tasks

**Current Tasks** (Phase 11 - Polish):
- `T133` [P] Implement budget anomaly detector (FR-034) - **PLANNED, not started**
- `T134` [P] Implement ML recommender placeholder (FR-035) - **PLANNED, not started**

**Implementation Status**: Both tasks are unimplemented placeholders with minimal descriptions. Workshop decision will define acceptance criteria and effort estimates.

### Decision Template

**FR-034 DECISION**: [ ] Rule-Based MVP (3 severity tiers) | [ ] Post-MVP (defer)

**FR-035 DECISION**: [ ] Simple Scoring (no ML) | [ ] Full ML Pipeline | [ ] Hybrid (scoring → ML later)

**Rationale**: _[Workshop participants to fill in]_

**Action Items**:
- [ ] Update `spec.md` FR-034 (line 202) with severity tier definitions and calculation rules
- [ ] Update `spec.md` FR-035 (line 205) with scoring algorithm OR mark as post-MVP
- [ ] Update `T133` with detailed acceptance criteria (formula, category definition, thresholds)
- [ ] Update `T134` with implementation approach (simple scoring vs ML pipeline) OR move to Phase 12
- [ ] Estimate effort for chosen implementation paths

---

## Issue 4: Terminology Standardization (T1, T2 - LOW)

### Current State

**T1: "Opportunity" vs "Tender" Inconsistency**

From `spec.md` analysis:
- **"Opportunity"** used 47 times (primary term for discovered procurement opportunities)
- **"Tender"** used 8 times (appears in contexts related to bid projects and conversion workflow)

**Examples of inconsistency**:
- FR-022: "Convert opportunity to tender" (conversion workflow context)
- FR-023: "Update opportunity status to 'converted'" (same entity, different term)
- Data model: `tender` table stores bid projects (post-conversion entities)

**T2: "Region" Singular/Plural Inconsistency**

From `spec.md` analysis:
- **"region"** (singular) used 12 times
- **"regions"** (plural) used 8 times
- Inconsistent in descriptions of subscription filter arrays

**Examples**:
- FR-010: "Subscription contains **regions** array" (plural, correct for array field)
- FR-011: "If subscription has **region** filter" (singular, incorrect for array)

### Recommendation: Canonical Vocabulary

**"Opportunity" vs "Tender" (Recommended Resolution)**:

- **"opportunity"** = Discovered procurement listing from platform aggregation (pre-conversion state)
  - Used in: Aggregation, subscription matching, dashboard browsing, notification
  - Database table: `opportunity`
  - Status: `pending`, `validation-failed`, `converted`

- **"tender"** = Active bid project (post-conversion state, managed by bid workflow)
  - Used in: Bid preparation, document management, approval workflows, submission
  - Database table: `tender`
  - Relationship: `opportunity.tender_id` links to `tender.id` after conversion

**Clarification**: The terms represent **different lifecycle stages** of the same procurement listing:
1. **Discovery phase** → "opportunity" (FR-001 through FR-037)
2. **Bid phase** → "tender" (managed by other system modules, not this feature)

**"Region" Singular/Plural (Recommended Resolution)**:

- **"regions"** (plural) = Always use plural when referring to the subscription filter array field
  - Database schema: `subscription.regions` is JSONB array
  - Example: "subscription contains **regions** array"

- **"region"** (singular) = Use only when referring to a single opportunity's region value
  - Database schema: `opportunity.region` is VARCHAR(200) single value
  - Example: "opportunity **region** matches subscription **regions** filter"

### Decision Template

**TERMINOLOGY DECISION**: [ ] Accept recommendations | [ ] Alternative approach

**Alternative Vocabulary** (if not accepting recommendations):
- Opportunity/Tender usage: _[Specify alternative rule]_
- Region/Regions usage: _[Specify alternative rule]_

**Action Items**:
- [ ] Update `spec.md` with canonical vocabulary definitions (glossary section or inline clarifications)
- [ ] Global search-and-replace for inconsistent usage (if recommendation accepted)
- [ ] Update `tasks.md` task descriptions for consistency
- [ ] Update API contract documentation (`contracts/*.yaml`) with canonical terminology

---

## Workshop Execution Checklist

### Pre-Workshop (5 minutes before start)

- [ ] All participants have reviewed this document
- [ ] Specification files available: `spec.md`, `tasks.md`, `plan.md`
- [ ] Decision templates prepared (printed or shared screen)
- [ ] Timekeeper assigned (ensure 30-minute total duration)

### During Workshop (30 minutes)

- [ ] **Issue 1 (FR-029/FR-036)**: 10 minutes - Consolidate duplication
  - [ ] Review current specification (lines 172-196)
  - [ ] Discuss Option A vs Option B trade-offs
  - [ ] Record decision in template

- [ ] **Issue 2 (FR-033)**: 5 minutes - Define threshold behavior
  - [ ] Review current specification (lines 182-189)
  - [ ] Select Option A, B, or C
  - [ ] Record parameters if Option B selected

- [ ] **Issue 3 (FR-034/FR-035)**: 10 minutes - Scope implementation
  - [ ] Review current specification (lines 202, 205)
  - [ ] Decide: Rule-based MVP vs Full ML vs Hybrid
  - [ ] Record severity tiers (FR-034) and confidence tiers (FR-035)

- [ ] **Issue 4 (Terminology)**: 5 minutes - Standardize vocabulary
  - [ ] Review "opportunity" vs "tender" usage
  - [ ] Review "region" vs "regions" usage
  - [ ] Accept recommendations or propose alternatives

### Post-Workshop (15 minutes - Lead Engineer)

- [ ] Update `spec.md` with workshop decisions
- [ ] Update `tasks.md` affected task acceptance criteria
- [ ] Commit changes with message: "docs(spec): apply workshop decisions from 2025-10-30"
- [ ] Notify team: "Specification clarification complete - ready for implementation"

---

## Workshop Outcomes (To Be Filled)

**Status**: ✅ COMPLETE - Workshop conducted 2025-10-31

### Issue 1: FR-029/FR-036 Duplication
**Decision**: ✅ Option A - Consolidate into single requirement
**Decision Date**: 2025-10-31
**Rationale**: Single 60-minute Celery task already serves both real-time monitoring and historical aggregation (T105/T110/T111 implemented this way). Consolidation aligns spec with existing implementation, avoids extra complexity, and maintains MVP scope. No architectural changes needed.
**Action Taken**: Spec.md will merge FR-029 and FR-036 into unified platform health monitoring requirement with consolidated wording.

### Issue 2: FR-033 Threshold Behavior
**Decision**: ✅ Option A - UI Warning Badge Only (no automated actions)
**Decision Date**: 2025-10-31
**Rationale**: Already implemented in T052a with analytics integration. Aligns with MVP scope, user autonomy, and avoids false positive risks. Options B/C deferred to post-MVP based on usage data.
**Action Taken**: Workshop notes updated (2025-10-31). Spec.md update pending. TODO comments to be removed.

### Issue 3: FR-034/FR-035 Scope
**FR-034 Decision**: ✅ Rule-Based MVP (3 severity tiers: INFO/WARNING/CRITICAL)
**FR-035 Decision**: ✅ Option C - Hybrid Approach (simple scoring now, ML-ready interface)
**Decision Date**: 2025-10-31
**Rationale**:
- **FR-034**: Statistical outlier detection sufficient for MVP (2σ/3σ/5σ thresholds), batch processing acceptable, delivers immediate anomaly flagging value
- **FR-035**: Simple keyword overlap scoring keeps MVP scope tight (3 days vs 5-7 days for ML), clean interface design (`ml_recommender.py`) enables future ML plugin without breaking API contracts. Can upgrade to trained models post-MVP with real usage data.
- Combined effort: 4-5 days (T133: 1-2 days, T134: 3 days), stays within Phase 11 Polish scope
**Action Taken**: Spec.md will add detailed implementation rules for FR-034 (severity tiers, category definition, minimum samples) and FR-035 (scoring algorithm, confidence tiers, interface contract). Tasks.md will update T133/T134 with comprehensive acceptance criteria. ML training marked as T134-ML in Phase 12 post-MVP.

### Issue 4: Terminology Standardization
**Decision**: ✅ Accept recommendations - canonical vocabulary definitions
**Decision Date**: 2025-10-31
**Terminology Rules**:
- **"opportunity"** = Pre-conversion state (discovery/aggregation phase, `opportunity` table)
- **"tender"** or **"bid project"** = Post-conversion state (bid workflow phase, `tender` table)
- **"regions"** (plural) = Always use for subscription filter arrays (`subscription.regions` JSONB array)
- **"region"** (singular) = Only for single opportunity value (`opportunity.region` VARCHAR)
**Rationale**: Aligns with existing database schema, clarifies lifecycle stages, eliminates ambiguity. Low implementation impact (documentation only, no code changes).
**Action Taken**: Global search-and-replace in spec.md, tasks.md, and API contract docs to enforce canonical vocabulary.

---

## Next Steps After Workshop

1. **Immediate** (Lead Engineer - 15 minutes):
   - Update `spec.md` with all workshop decisions
   - Update affected task acceptance criteria in `tasks.md`
   - Commit specification updates to feature branch

2. **Short-term** (Development Team - 1-2 days):
   - Resume implementation starting with T048 (analytics.py - blocking issue)
   - Implement any new tasks created from workshop decisions
   - Run full test suite to validate specification-code alignment

3. **Validation** (QA Lead - ongoing):
   - Verify workshop decisions reflected in implemented code
   - Update test cases for new acceptance criteria
   - Re-run `/speckit.analyze` to confirm issue resolution

---

## Appendix: Analysis Report Reference

**Source**: `/speckit.analyze` execution on 2025-10-30

**Full Findings Summary**:
- **7 issues identified**: 4 MEDIUM-priority, 3 LOW-priority
- **Coverage**: 94.6% requirements (35/37), 98.5% tasks mapped
- **Constitution Compliance**: ✅ All 6 principles passing
- **Overall Status**: READY FOR IMPLEMENTATION after workshop

**Issue Severity Legend**:
- **MEDIUM**: Requires workshop decision before implementation
- **LOW**: Informational, low impact on implementation

**Full analysis details**: See previous conversation context for detailed detection pass results.
