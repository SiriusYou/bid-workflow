# Requirements Clarification Checklist

**Date**: 2025-10-22
**Task**: Clarify 3 HIGH-severity ambiguities identified in `/speckit.analyze`
**Status**: ✅ Complete

## Clarifications Applied

### 1. FR-010: Budget Range Overlap Calculation ✅

**Original Ambiguity**: Formula for budget overlap was underspecified - how to handle partial overlaps, non-overlapping ranges, and missing budget filters.

**Clarification Added**:
- **Overlap calculation**: `overlap_amount = min(subscription.budget_max, opportunity.budget_max) - max(subscription.budget_min, opportunity.budget_min)`
- **Budget score**: `budget_score = max(0, overlap_amount) / (subscription.budget_max - subscription.budget_min)`
- **No overlap case**: If ranges don't intersect, `budget_score = 0`
- **No filter case**: If subscription has no budget constraints (both None), `budget_score = 1.0` (neutral/full match)
- **Total formula**: `match_score = (keyword_score * 0.4) + (region_score * 0.3) + (budget_score * 0.3)`

**Impact**: Eliminates implementation ambiguity in matcher service (T029). Developers now have precise formula for budget scoring.

---

### 2. FR-030: RPA Timeout Clock Start Time ✅

**Original Ambiguity**: When does `seconds_elapsed` start counting - at platform failure detection, at queue insertion, or at RPA worker pickup?

**Clarification Added**:
- **Clock start**: `seconds_elapsed` begins counting from the moment the platform health monitor **detects a validation failure** (status transitions to "validation-failed" or "failed polls") and **queues the RPA intervention request**
- **Timeout threshold**: 180 seconds represents maximum acceptable delay before human intervention required
- **Rationale**: Clock starts at detection to capture total system response time, not just RPA execution time

**Impact**: Critical for RPA priority queue implementation (T107). Ensures consistent urgency calculation across platform adapters.

---

### 3. FR-033: Match Rate Calculation Scope ✅

**Original Ambiguity**: Should `opportunities_discovered_in_period` include validation-failed opportunities or only successfully validated ones?

**Clarification Added**:
- **Scope**: `opportunities_discovered_in_period` counts **ALL opportunities** discovered during time window regardless of validation status (includes validation-failed opportunities)
- **Rationale**: Match rate measures subscription effectiveness at identifying relevant opportunities from the total pool, not just successfully validated ones
- **Diagnostic value**: If subscription consistently matches validation-failed opportunities, this indicates:
  1. Overly broad subscription filters needing refinement
  2. Systemic platform data quality issues requiring investigation

**Impact**: Affects analytics calculations (T132). Including failed opportunities provides better diagnostic signal for subscription quality.

---

## Validation Criteria

- [X] All 3 HIGH-severity ambiguities addressed with explicit formulas/definitions
- [X] Clarifications provide sufficient detail for implementation (no "TBD" or "to be determined")
- [X] Rationales explain "why" these decisions were made (not just "what")
- [X] Edge cases explicitly handled (no overlap, no filter, validation failures)
- [X] Clarifications integrated directly into FR definitions (not separate notes)
- [X] No new ambiguities introduced by clarifications
- [X] Terminology consistent with existing spec (validation-failed, budget_score, etc.)

---

## Implementation Readiness

| Requirement | Before Clarification | After Clarification | Tasks Affected |
|-------------|----------------------|---------------------|----------------|
| **FR-010** | ⚠️ Ambiguous formula | ✅ Precise calculation | T029 (matcher service) |
| **FR-030** | ⚠️ Undefined clock start | ✅ Clear trigger point | T107 (RPA priority queue) |
| **FR-033** | ⚠️ Unclear scope | ✅ Explicit inclusion criteria | T132 (analytics calculations) |

---

## Next Steps

1. **Review updated spec.md** - Verify clarifications don't conflict with other requirements
2. **Update affected tasks** - Ensure T029, T107, T132 reflect clarified definitions
3. **Run `/speckit.analyze` again** - Verify HIGH-severity ambiguities resolved
4. **Proceed with implementation** - Specification is now **READY FOR IMPLEMENTATION**

---

## Notes

- All clarifications follow existing spec patterns (inline bold notes after requirement)
- No constitution principle violations introduced
- Clarifications maintain backward compatibility with existing tasks
- These 3 ambiguities were the only HIGH-severity issues blocking implementation
