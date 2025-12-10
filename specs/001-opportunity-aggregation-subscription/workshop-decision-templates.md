# Workshop Decision Templates

**Purpose**: Structured decision recording forms for 30-minute specification clarification workshop
**Date**: 2025-10-30
**Format**: Print or share screen during workshop for real-time decision capture

---

## Decision Template 1: FR-029/FR-036 Duplication Resolution

### Context Summary

Both requirements specify "60-minute intervals" for platform health monitoring/aggregation

### Decision Options

**☐ Option A: Consolidate (Single Process)**

- Merge FR-029 and FR-036 into unified requirement
- One Celery task serves both real-time monitoring AND historical aggregation
- Simpler architecture, single 60-minute cron job

**Pros**:

- ✅ Eliminates duplication
- ✅ Simpler codebase (single Celery task)
- ✅ Lower infrastructure overhead

**Cons**:

- ❌ Less flexible for future tuning (e.g., if real-time needs 5-minute frequency)
- ❌ Couples monitoring alerting with data aggregation

---

**☐ Option B: Keep Separate with Clarified Purpose**

- FR-029 = Real-time detection and alerting (60 minutes configurable)
- FR-036 = Historical data collection and retention (60 minutes fixed)
- Two distinct purposes with potential for independent tuning

**Pros**:

- ✅ Flexibility for future frequency changes (e.g., 5-min alerts, 60-min aggregation)
- ✅ Clear separation of concerns (alerting vs data persistence)
- ✅ Easier to add real-time monitoring without changing aggregation

**Cons**:

- ❌ More complex (two Celery tasks instead of one)
- ❌ Risk of duplicated code if not carefully structured

---

### Decision Record

**CHOSEN OPTION**: ☐ A | ☐ B

**Decision Rationale** (why chosen):

```text
[Workshop participants fill in - 2-3 sentences explaining the decision logic]
```

**Parameters** (if Option B selected):

- FR-029 monitoring frequency: _[e.g., 60 minutes]_
- FR-036 aggregation frequency: _[e.g., 60 minutes]_
- Are frequencies independently configurable? _[Yes/No]_

**Impact Assessment**:

- Code changes required: ☐ Yes (Option B) | ☐ No (Option A)
- Task breakdown changes: ☐ Yes (Option B) | ☐ No (Option A)
- Documentation updates: ☐ Yes (both options)

**Action Items**:

- [ ] Update `spec.md` lines 172-196 with chosen wording (Lead Engineer)
- [ ] Update `tasks.md` T105/T110/T111 if task splitting needed (Lead Engineer)
- [ ] Document architectural decision in `plan.md` (Lead Engineer)

**Signed Off**:

- Product Owner: _________________ Date: _________
- Lead Engineer: _________________ Date: _________
- QA Lead: _________________ Date: _________

---

## Decision Template 2: FR-033 Threshold Behavior Definition

### Context Summary

Specification says "Flag subscriptions with match_rate <10%" but behavior is undefined

### Decision Options

**☐ Option A: UI Warning Badge Only**

- Display "⚠️ 低匹配率 (<10%)" badge next to subscription
- Tooltip explains 7-day rolling window calculation
- **No system action** - purely informational
- User can continue using subscription without restrictions

**Pros**:

- ✅ Minimal implementation (frontend only)
- ✅ No risk of breaking user workflows
- ✅ User remains in control

**Cons**:

- ❌ Users may ignore warnings
- ❌ No proactive quality management

**Effort Estimate**: 1-2 hours (frontend badge component)

---

**☐ Option B: Auto-Pause After Sustained Low Quality**

- Display UI warning badge (same as Option A)
- After **N consecutive days** below threshold → auto-pause subscription
- Send notification: "订阅已暂停 - 连续N天匹配率<10%，建议调整关键词/地区"
- User must manually reactivate after reviewing filters

**Pros**:

- ✅ Proactive quality management
- ✅ Encourages subscription maintenance
- ✅ Reduces noise from irrelevant subscriptions

**Cons**:

- ❌ More complex (backend state tracking required)
- ❌ May frustrate users if auto-pause is too aggressive
- ❌ Requires new database fields + service logic

**Effort Estimate**: 4-6 hours (backend tracking + frontend integration)

---

**☐ Option C: Admin Notification Queue**

- Display UI warning badge (same as Option A)
- Low-quality subscriptions added to **Admin Review Queue** after 7+ days below threshold
- Admin dashboard shows: "X subscriptions need review"
- Admin can proactively contact users or suggest filter improvements

**Pros**:

- ✅ Proactive but not disruptive to users
- ✅ Enables admin-driven user engagement
- ✅ Centralized quality management

**Cons**:

- ❌ Significant scope expansion (admin dashboard + queue management)
- ❌ Requires admin resources for subscription quality review
- ❌ Not suitable for MVP

**Effort Estimate**: 1-2 days (admin queue service + dashboard UI)

---

### Decision Record

**CHOSEN OPTION**: ☐ A | ☐ B | ☐ C

**Decision Rationale** (why chosen):

```text
[Workshop participants fill in - 2-3 sentences explaining the decision logic]
```

**Parameters** (if Option B selected):

- Consecutive days threshold: _[e.g., 3 days, 5 days, 7 days]_
- Notification channel: ☐ DingTalk | ☐ Email | ☐ Both
- Reactivation workflow: ☐ Manual only | ☐ Auto-retry after filter changes
- Grace period message: _[e.g., "订阅将在3天后暂停" warning before auto-pause]_

**Parameters** (if Option C selected):

- Admin queue threshold: _[e.g., 7 days below 10%]_
- Admin notification frequency: _[e.g., daily digest]_
- Queue prioritization: ☐ By user impact | ☐ By subscription age | ☐ FIFO

**Impact Assessment**:

- T048 (analytics.py): ☐ No changes (Option A) | ☐ Add tracking logic (Option B/C)
- T052a (frontend): ☐ Badge only (all options) | ☐ + Status indicator (Option B)
- New tasks required: ☐ Yes (Option B/C) | ☐ No (Option A)

**Action Items**:

- [ ] Update `spec.md` FR-033 (lines 182-189) with explicit behavior (Lead Engineer)
- [ ] Update `T048` acceptance criteria if backend changes needed (Lead Engineer)
- [ ] Update `T052a` frontend implementation with chosen behavior (Lead Engineer)
- [ ] Add new tasks to `tasks.md` if Option B or C selected (Lead Engineer)

**Signed Off**:

- Product Owner: _________________ Date: _________
- Lead Engineer: _________________ Date: _________
- QA Lead: _________________ Date: _________

---

## Decision Template 3: FR-034/FR-035 Implementation Scope

### Context Summary

Budget anomaly detection (FR-034) and ML recommendations (FR-035) lack implementation details

### FR-034: Budget Anomaly Detection

**☐ Option A: Rule-Based MVP (3 Severity Tiers)**

- INFO: 2σ < budget < 3σ (moderate outlier)
- WARNING: 3σ < budget < 5σ (significant outlier)
- CRITICAL: budget > 5σ (extreme outlier)
- Minimum 30 opportunities per category for statistical validity
- Category = `(region, procurement_type)` tuple
- Batch processing during daily aggregation (not real-time)

**Pros**:

- ✅ Simple statistical calculation (numpy, no ML)
- ✅ MVP-ready (1-2 days implementation)
- ✅ Clear severity tiers for user action prioritization

**Cons**:

- ❌ Less sophisticated than ML-based anomaly detection
- ❌ May have false positives in categories with high variance

**Effort Estimate**: 1-2 days (T133 implementation + unit tests)

---

**☐ Option B: Post-MVP (Defer Entirely)**

- Mark FR-034 as "Future Enhancement"
- Focus MVP on core discovery and subscription matching
- Revisit after MVP validation with real user feedback

**Pros**:

- ✅ Fastest path to MVP delivery
- ✅ Reduces implementation risk

**Cons**:

- ❌ Misses opportunity to provide budget insight value in MVP
- ❌ May require specification rework if users demand budget analysis

**Effort Estimate**: 0 days (mark task as post-MVP)

---

### FR-035: ML-Powered Recommendations

**☐ Option A: Simple Keyword Overlap Scoring (No ML)**

- Score = weighted overlap between subscription keywords and opportunity keywords
- 3 confidence tiers: 0.5-0.7 (Suggested), 0.7-0.85 (Recommended), 0.85+ (Highly Recommended)
- Update frequency: After each aggregation run (30-minute intervals)
- Explainability: Show matching keywords + historical win rate

**Pros**:

- ✅ MVP-ready (2-3 days implementation)
- ✅ No ML training infrastructure required
- ✅ Explainable to users (keyword matches visible)

**Cons**:

- ❌ Less personalized than true ML recommendations
- ❌ Doesn't learn from user behavior over time

**Effort Estimate**: 2-3 days (T134 simple scoring implementation)

---

**☐ Option B: Full ML Pipeline (Collaborative Filtering)**

- Model: Collaborative filtering + content-based hybrid (scikit-learn or LightGBM)
- Training data: 6+ months subscription history, win/loss outcomes, bid amounts
- Update frequency: Weekly model retraining + daily inference
- Explainability: SHAP values or feature importance visualization

**Pros**:

- ✅ Personalized recommendations based on user behavior
- ✅ Continuous improvement as data accumulates

**Cons**:

- ❌ Requires ML infrastructure (model serving, monitoring, A/B testing)
- ❌ Requires 6+ months historical data (not available in MVP)
- ❌ Significant scope expansion (5-7 days + data science expertise)

**Effort Estimate**: 5-7 days (T134 full ML pipeline + infrastructure)

---

**☐ Option C: Hybrid (Simple Scoring → ML Later)**

- Phase 1 (MVP): Simple overlap scoring with `ml_recommender.py` interface
- Phase 2 (Post-MVP): Plug in trained ML model without API changes
- Interface design: `def get_recommendations(user_id: int, confidence_threshold: float) -> List[Opportunity]`

**Pros**:

- ✅ Delivers value in MVP with simple scoring
- ✅ Infrastructure-ready for future ML without breaking changes
- ✅ Allows iterative improvement

**Cons**:

- ❌ Requires careful interface design upfront
- ❌ May need API contract updates if ML features differ significantly

**Effort Estimate**: MVP: 2-3 days (simple scoring), Post-MVP: +5-7 days (ML pipeline)

---

### Decision Record

**FR-034 DECISION**: ☐ Rule-Based MVP | ☐ Post-MVP (Defer)

**FR-034 Parameters** (if Rule-Based MVP selected):

- Severity tiers: ☐ 3 tiers (INFO/WARNING/CRITICAL) | ☐ Custom: _[specify]_
- Category definition: ☐ (region, procurement_type) | ☐ Custom: _[specify]_
- Minimum sample size: ☐ 30 opportunities | ☐ Custom: _[specify]_
- Calculation frequency: ☐ Daily batch | ☐ Real-time per opportunity

**FR-034 Rationale**:

```text
[Workshop participants fill in - 2-3 sentences explaining the decision logic]
```

---

**FR-035 DECISION**: ☐ Simple Scoring | ☐ Full ML Pipeline | ☐ Hybrid

**FR-035 Parameters** (for all options):

- Confidence tiers: ☐ 3 tiers (Suggested/Recommended/Highly Recommended) | ☐ Custom: _[specify]_
- Update frequency: ☐ After each aggregation (30min) | ☐ Daily | ☐ Weekly
- Explainability: ☐ Show matching keywords | ☐ SHAP values | ☐ Feature importance

**FR-035 Rationale**:

```text
[Workshop participants fill in - 2-3 sentences explaining the decision logic]
```

---

**Impact Assessment**:

- T133 (budget anomaly): ☐ Implement MVP | ☐ Defer to Phase 12
- T134 (recommendations): ☐ Simple scoring | ☐ Full ML | ☐ Hybrid interface
- New tasks required: ☐ Yes (if ML pipeline selected) | ☐ No

**Action Items**:

- [ ] Update `spec.md` FR-034 (line 202) with severity tiers and calculation rules (Lead Engineer)
- [ ] Update `spec.md` FR-035 (line 205) with scoring algorithm OR mark as post-MVP (Lead Engineer)
- [ ] Update `T133` acceptance criteria with formula, thresholds, edge cases (Lead Engineer)
- [ ] Update `T134` with implementation approach (simple vs ML) (Lead Engineer)
- [ ] Add ML pipeline tasks to Phase 12 if Hybrid or Full ML selected (Lead Engineer)

**Signed Off**:

- Product Owner: _________________ Date: _________
- Lead Engineer: _________________ Date: _________
- QA Lead: _________________ Date: _________

---

## Decision Template 4: Terminology Standardization

### Context Summary

Inconsistent usage of "opportunity" vs "tender" and "region" vs "regions" across specification

### "Opportunity" vs "Tender" Vocabulary

**Current Usage Analysis**:

- "opportunity" used 47 times (discovery phase)
- "tender" used 8 times (bid project phase, conversion workflow)

**☐ Accept Recommendation: Lifecycle-Based Distinction**

- **"opportunity"** = Discovered procurement listing from platform aggregation (pre-conversion)
  - Status: `pending`, `validation-failed`, `converted`
  - Database: `opportunity` table
  - Used in: Aggregation, subscription matching, dashboard, notification

- **"tender"** = Active bid project (post-conversion, managed by bid workflow)
  - Database: `tender` table
  - Relationship: `opportunity.tender_id` links after conversion (FR-022)
  - Used in: Bid preparation, document management, approval, submission

**Rationale**: Terms represent **different lifecycle stages**, not inconsistent naming

---

**☐ Alternative Approach**:

```text
[If not accepting recommendation, specify alternative vocabulary rule]

Example alternatives:
- Use "opportunity" exclusively, rename "tender" table to "opportunity_project"
- Use "tender" exclusively, rename "opportunity" to "tender_discovery"
- Other: [specify]
```

---

### "Region" vs "Regions" Vocabulary

**Current Usage Analysis**:

- "region" (singular) used 12 times
- "regions" (plural) used 8 times
- Inconsistent in subscription filter array descriptions

**☐ Accept Recommendation: Array Context Determines Plurality**

- **"regions"** (plural) = Always use when referring to subscription filter array
  - Database: `subscription.regions` is JSONB array
  - Example: "subscription contains **regions** array"

- **"region"** (singular) = Use when referring to single opportunity value
  - Database: `opportunity.region` is VARCHAR(200)
  - Example: "opportunity **region** matches subscription **regions** filter"

**Rationale**: Plurality matches database schema field types

---

**☐ Alternative Approach**:

```text
[If not accepting recommendation, specify alternative vocabulary rule]

Example alternatives:
- Use "regions" exclusively (both singular and plural contexts)
- Use "region" exclusively with contextual clarification "(array of regions)"
- Other: [specify]
```

---

### Decision Record

**"Opportunity" vs "Tender" DECISION**: ☐ Accept Recommendation | ☐ Alternative Approach

**Alternative Vocabulary** (if applicable):

```text
[Specify alternative rule - e.g., "Use 'opportunity' exclusively, rename tender table"]
```

**Rationale**:

```text
[Workshop participants fill in - 2-3 sentences explaining the decision logic]
```

---

**"Region" vs "Regions" DECISION**: ☐ Accept Recommendation | ☐ Alternative Approach

**Alternative Vocabulary** (if applicable):

```text
[Specify alternative rule - e.g., "Use 'regions' exclusively in all contexts"]
```

**Rationale**:

```text
[Workshop participants fill in - 2-3 sentences explaining the decision logic]
```

---

**Impact Assessment**:

- spec.md updates: ☐ Search-and-replace required | ☐ Inline clarifications only
- tasks.md updates: ☐ Task descriptions need consistency fixes | ☐ No changes
- API contracts: ☐ Update OpenAPI terminology | ☐ No changes
- Database schema: ☐ Rename tables/fields | ☐ No changes (vocabulary only)

**Action Items**:

- [ ] Add glossary section to `spec.md` with canonical vocabulary (Lead Engineer)
- [ ] Global search-and-replace for inconsistent usage (Lead Engineer)
- [ ] Update `tasks.md` task descriptions for terminology consistency (Lead Engineer)
- [ ] Update API contract documentation (`contracts/*.yaml`) (Lead Engineer)
- [ ] Document vocabulary decisions in `plan.md` Architecture section (Lead Engineer)

**Signed Off**:

- Product Owner: _________________ Date: _________
- Lead Engineer: _________________ Date: _________
- QA Lead: _________________ Date: _________

---

## Workshop Completion Summary

**Workshop Date**: _____________ **Duration**: _______ minutes

**Attendance**:

- [ ] Product Owner: _________________
- [ ] Lead Engineer: _________________
- [ ] QA Lead: _________________

**Decisions Made**:

1. FR-029/FR-036 Duplication: ☐ Consolidate | ☐ Keep Separate
2. FR-033 Threshold Behavior: ☐ UI Warning | ☐ Auto-Pause | ☐ Admin Queue
3. FR-034 Budget Anomaly: ☐ Rule-Based MVP | ☐ Post-MVP
4. FR-035 ML Recommendations: ☐ Simple Scoring | ☐ Full ML | ☐ Hybrid
5. Terminology Standardization: ☐ Accept Recommendations | ☐ Alternatives

**Next Steps**:

- [ ] Lead Engineer updates `spec.md` within 24 hours
- [ ] Lead Engineer updates `tasks.md` affected tasks within 24 hours
- [ ] Lead Engineer commits specification updates to feature branch
- [ ] Team resumes implementation (starting with T048 - analytics.py)
- [ ] QA Lead re-runs `/speckit.analyze` to confirm issue resolution

**Estimated Implementation Delay from Workshop**: ☐ 0 days (no new tasks) | ☐ 1-2 days (new tasks added)

**Status**: ☐ Complete - Ready for Implementation | ☐ Follow-up Required

**Notes**:

```text
[Additional workshop notes, unresolved questions, follow-up items]
```
