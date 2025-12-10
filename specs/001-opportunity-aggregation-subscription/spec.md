# Feature Specification: Opportunity Aggregation & Subscription System

**Feature Branch**: `001-opportunity-aggregation-subscription`
**Created**: 2025-10-16
**Status**: Draft
**Input**: User description: "Opportunity Aggregation & Subscription System"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Discover New Tender Opportunities (Priority: P1)

A bid manager wants to automatically discover new tender opportunities from government procurement platforms without manually checking multiple websites daily.

**Why this priority**: This is the entry point for the entire bid workflow. Without opportunity discovery, the system provides no value. This is the foundation that all other features depend on.

**Independent Test**: Can be fully tested by configuring platform aggregation workers, triggering scheduled crawls, and verifying opportunities appear in the system database. Delivers immediate value by eliminating manual platform monitoring.

**Acceptance Scenarios**:

1. **Given** the system runs scheduled aggregation at 30-minute intervals, **When** a new tender is published on any supported platform (CCGP, Shanghai ZFCG, Guangdong ZFCG, Beijing GGZY), **Then** the tender appears as an opportunity in the system within 30 minutes
2. **Given** multiple platforms publish identical tenders (same title, agency, date), **When** aggregation runs, **Then** the system creates only one opportunity record with the earliest publication source
3. **Given** a platform is temporarily unavailable, **When** aggregation runs, **Then** the system logs the failure and retries at the next scheduled interval without affecting other platforms

---

### User Story 2 - Subscribe to Relevant Opportunities (Priority: P1)

A bid manager wants to create custom subscription filters to receive notifications only for opportunities matching their company's capabilities and strategic focus areas.

**Why this priority**: Without filtering, users would be overwhelmed by irrelevant opportunities. This enables users to focus on high-value targets and is essential for adoption.

**Independent Test**: Can be fully tested by creating subscriptions with various filter combinations (keywords, regions, budget ranges), adding matching/non-matching opportunities, and verifying only matching ones trigger notifications. Delivers value by reducing information overload.

**Acceptance Scenarios**:

1. **Given** a user creates a subscription with keywords ["IT infrastructure", "cloud"], regions ["Shanghai", "Beijing"], and budget range 500K-2M CNY, **When** a matching opportunity is discovered, **Then** the user receives a notification within 4 hours
2. **Given** a user has an active subscription, **When** an opportunity matches only 1 of 3 filter criteria (keyword but wrong region and budget), **Then** no notification is sent (all criteria must match)
3. **Given** a user has multiple active subscriptions, **When** an opportunity matches 2 different subscriptions, **Then** the user receives only 1 notification with both subscription names indicated

---

### User Story 3 - Receive Real-time and Digest Notifications (Priority: P1)

A bid manager wants to choose between instant notifications for critical opportunities and a daily digest email for regular monitoring, depending on urgency preferences.

**Why this priority**: Different opportunities require different response speeds. High-value or time-sensitive opportunities need immediate attention, while routine monitoring can be batched. Flexibility improves user experience and reduces notification fatigue.

**Independent Test**: Can be fully tested by creating subscriptions with different `notification_frequency` settings (realtime, daily_digest, weekly_digest) and channel toggles, triggering matches throughout the day, and verifying delivery timing per configuration. Delivers value by respecting user preferences and reducing interruptions.

**Acceptance Scenarios**:

1. **Given** a user enables email and DingTalk channels with `notification_frequency="realtime"`, **When** an opportunity matches, **Then** the user receives both notifications within 4 hours of the match timestamp
2. **Given** a user sets `notification_frequency="daily_digest"` with `digest_time="08:00"`, **When** 5 opportunities match throughout the previous day, **Then** the user receives a single digest email at 08:00 listing all 5 opportunities
3. **Given** a user enables calendar reminders with `notification_frequency="weekly_digest"`, **When** opportunities match during the week, **Then** the user receives one weekly digest and calendar invite at the configured digest time summarising all matches

---

### User Story 4 - Manage Subscription Lifecycle (Priority: P2)

A bid manager wants to pause, edit, or delete subscriptions as company priorities shift, without losing historical match data.

**Why this priority**: Business priorities change frequently. Users need flexibility to adjust filters, temporarily pause monitoring, or retire outdated subscriptions while preserving audit trails.

**Independent Test**: Can be fully tested by creating subscriptions, modifying filter criteria, pausing/resuming, and verifying match behavior changes accordingly while historical matches remain accessible. Delivers value by adapting to changing business needs.

**Acceptance Scenarios**:

1. **Given** a user has an active subscription, **When** the user sets `is_active` to false, **Then** new matching opportunities do not trigger notifications until reactivated
2. **Given** a user updates subscription keywords from ["construction"] to ["IT services"], **When** new opportunities are discovered, **Then** only opportunities matching the new keywords trigger notifications
3. **Given** a user deletes a subscription, **When** viewing historical data, **Then** past matches and notifications remain visible in audit logs for compliance

---

### User Story 5 - View Opportunity Dashboard (Priority: P2)

A bid manager wants to browse all discovered opportunities in a searchable, filterable dashboard to manually review potential targets beyond their automated subscriptions.

**Why this priority**: Not all valuable opportunities can be captured by automated filters. Users need the ability to manually explore, search, and convert opportunities they might have missed or discover new filtering patterns.

**Independent Test**: Can be fully tested by populating the database with diverse opportunities, using search/filter UI controls, and verifying results match query parameters. Delivers value by enabling manual discovery and filter refinement.

**Acceptance Scenarios**:

1. **Given** 100 opportunities exist in the system, **When** a user searches for "cloud computing", **Then** all opportunities containing "cloud computing" in title or agency name appear in results
2. **Given** opportunities from 4 different platforms, **When** a user filters by source platform "Shanghai ZFCG", **Then** only Shanghai ZFCG opportunities appear
3. **Given** opportunities with various publication dates, **When** a user sorts by publication date descending, **Then** most recent opportunities appear first

---

### User Story 6 - Convert Opportunity to Bid Project (Priority: P3)

A bid manager wants to convert a matched opportunity into an active bid project to begin the preparation workflow, carrying over all opportunity metadata.

**Why this priority**: This bridges opportunity discovery to the execution workflow. While important for workflow continuity, it depends on opportunities existing first and is less critical for MVP value demonstration.

**Independent Test**: Can be fully tested by selecting an opportunity, triggering conversion, and verifying a new bid project is created with copied metadata (title, deadlines, budget, source URL). Delivers value by eliminating manual data re-entry.

**Acceptance Scenarios**:

1. **Given** a user selects an opportunity with budget 1M CNY and deadline 2025-11-15, **When** the user converts it to a bid project, **Then** a new bid project is created with budget=1M CNY, submission_deadline=2025-11-15, and status="screening"
2. **Given** an opportunity is already converted to a bid project, **When** a user attempts to convert it again, **Then** the system shows an error "Opportunity already converted" and links to the existing project
3. **Given** a user converts an opportunity, **When** viewing the opportunity details, **Then** the opportunity status changes to "converted" and displays a link to the created bid project

---

### Edge Cases

- **What happens when a platform permanently changes its HTML structure?** The aggregation worker for that platform fails repeatedly, logs errors with platform identifier, and system administrators receive alerts to update the scraping logic. Other platforms continue functioning normally.

- **How does the system handle opportunities with missing or ambiguous budget information?** Opportunities are created with `budget_min` and `budget_max` as NULL. Budget-based subscription filters treat NULL budgets as "no match" (opt-in behavior). Users can still discover these via dashboard search.

- **What happens when notification delivery fails (email bounce, IM service down)?** The notification status is marked as "failed" with retry count incremented. System retries up to 3 times with exponential backoff. After 3 failures, an audit log entry is created and administrators are notified for manual intervention.

- **How does the system handle subscriptions with extremely broad criteria that match thousands of opportunities?** Subscription matching is throttled to process maximum 100 opportunities per batch. If a subscription matches >100 opportunities in a single aggregation cycle, the system sends a warning notification to the user suggesting they narrow their filters and includes only the top 100 by match score.

- **What happens when an opportunity deadline changes after initial discovery?** The system does not automatically update deadlines from re-crawls (to avoid overwriting user corrections). If deadline extraction detects a change, it creates an audit log entry for manual review but does not modify the stored deadline.

- **How does the system handle duplicate subscriptions with identical filter criteria?** The system allows duplicate subscriptions (different names, same filters) and sends separate notifications for each. This supports use cases where different team members want independent tracking of the same criteria.

## Requirements *(mandatory)*

### Functional Requirements

**Opportunity Aggregation**:

- **FR-001**: System MUST aggregate tender opportunities from China Government Procurement Network (CCGP), Shanghai ZFCG, Guangdong ZFCG, and Beijing GGZY platforms on a 30-minute scheduled interval
- **FR-002**: System MUST deduplicate opportunities across platforms using **deterministic matching** (per Constitution II: "clarity over cleverness"):
  1. Exact title match (case-insensitive via `LOWER()`, whitespace normalized via `TRIM(regexp_replace(..., '\s+', ' '))`)
  2. AND exact publishing agency match (case-insensitive via `LOWER()`)
  3. AND deadline within ±24 hours

  If all 3 conditions met, mark as duplicate and preserve earliest-discovered opportunity (earliest `created_at`).

  **Rationale**: Deterministic algorithm avoids threshold tuning complexity, Levenshtein/fuzzy matching performance overhead, and false positive debugging. Title/agency exact matching ensures high precision while ±24 hour deadline tolerance handles minor formatting variations across platforms. NFKC normalization for CJK variant handling is deferred to post-MVP enhancement (see T032b)
- **FR-003**: System MUST extract and store the following attributes from each opportunity: source platform, tender title, publishing agency, budget range (min/max), publication date, deadline, and source URL
- **FR-004**: System MUST assign each opportunity a unique identifier and creation timestamp upon discovery
- **FR-037**: System MUST reset platform_poll_state.last_new_opportunity_timestamp to NULL (triggering full scan on next poll) after 3 consecutive failed polls for a platform. This automatic failure recovery prevents data loss from extended platform issues. After successful poll following reset, timestamp updates to most recent opportunity publication_date. Manual administrator reset available via platform management dashboard.

**Subscription Management**:

- **FR-005**: Users MUST be able to create subscriptions with filter criteria including: keywords (text array), regions (text array), and budget range (min/max)
- **FR-006**: Users MUST be able to configure notification delivery: toggle channels (email, DingTalk, calendar) per subscription, select `notification_frequency` (realtime/daily_digest/weekly_digest) per subscription, and set a global `digest_time` (default 08:00) at the user profile level that applies to all digest-style notifications across all subscriptions
- **FR-007**: System MUST allow users to activate, deactivate, update, and delete their own subscriptions
- **FR-008**: System MUST support multiple active subscriptions per user with independent filter criteria

**Subscription Matching**:

- **FR-009**: System MUST evaluate each newly discovered opportunity against all active subscriptions within 4 hours of discovery
- **FR-010**: System MUST calculate a match score (0.0-1.0) based on: keyword overlap (0.4 weight), region match (0.3 weight), budget range overlap (0.3 weight).

  **Keyword matching algorithm** *(clarified 2025-10-17)*: Use PostgreSQL full-text search with `to_tsvector('chinese', opportunity.tender_title || ' ' || opportunity.publishing_agency)` against `plainto_tsquery('chinese', subscription_keyword)` for each subscription keyword. If full-text search fails to match, fallback to case-insensitive substring matching using `ILIKE '%keyword%'`. Score = (matching_keywords / total_subscription_keywords). This dual approach ensures robust matching across varying text complexity while maintaining performance.

  **Region matching algorithm** *(clarified 2025-10-30)*: Use **hierarchical prefix matching** with fallback to exact match. Regions are stored as text arrays in Chinese administrative hierarchy (省/直辖市 → 市 → 区). Matching logic:
  1. **Exact match**: Opportunity region string equals any subscription region string (case-insensitive) → Full match (region_score = 1.0)
  2. **Hierarchical prefix match**: Opportunity region starts with any subscription region prefix → Partial match (region_score = 1.0). **Example**: subscription region "上海" matches opportunity region "上海市浦东新区" (prefix match at province/municipality level)
  3. **No match**: No exact or prefix matches → region_score = 0.0
  4. **No filter case**: If subscription has empty regions array (no filter), region_score = 1.0 (neutral/full match, matches all regions)

  **Implementation**: `region_score = 1.0 IF opportunity.region IN subscription.regions OR ANY(subscription.regions) IS PREFIX OF opportunity.region ELSE 0.0`. This algorithm supports both broad regional targeting (e.g., "上海" matches all Shanghai opportunities) and specific district targeting (e.g., "上海市浦东新区" matches only Pudong opportunities). **QA Test Cases**: subscription ["上海"] + opportunity "上海市浦东新区" → match; subscription ["北京市海淀区"] + opportunity "北京市朝阳区" → no match; subscription [] + opportunity "任意地区" → match (no filter).

  **Budget range overlap calculation**: If subscription has budget_min and budget_max, calculate overlap as `overlap_amount = min(subscription.budget_max, opportunity.budget_max) - max(subscription.budget_min, opportunity.budget_min)`, then `budget_score = max(0, overlap_amount) / (subscription.budget_max - subscription.budget_min)`. **Example**: subscription budget 500K-2M CNY, opportunity budget 800K-1.5M CNY → overlap = min(2M, 1.5M) - max(500K, 800K) = 700K, budget_score = 700K / 1.5M = 0.467. If no overlap exists (ranges don't intersect), budget_score = 0. If subscription has no budget filter (both None), budget_score = 1.0 (neutral/full match). Total match_score = (keyword_score * 0.4) + (region_score * 0.3) + (budget_score * 0.3)
- **FR-011**: System MUST consider a subscription matched only if ALL specified criteria have non-zero matches (AND logic, not OR)
- **FR-012**: System MUST record each match in a subscription_matches table with subscription_id, opportunity_id, match_score, and matched_at timestamp

**Notification Delivery**:

- **FR-013**: System MUST send realtime notifications within 4 hours of subscription match creation timestamp (matched_at field in subscription_match table) for subscriptions with notification_frequency "realtime"
- **FR-014**: System MUST send digest notifications at the user-specified `digest_time` (default 08:00) for subscriptions with `notification_frequency` of `daily_digest` or `weekly_digest`, containing all opportunities matched since the last digest window
- **FR-015**: System MUST deliver notifications via email using Alibaba Cloud DirectMail and via IM using DingTalk API based on subscription channel preferences. *(MVP implementation: See tasks.md Phase 5 and Phase 12 for structured stub approach with production API work deferred to T060-PROD, T061-PROD, T062-PROD)*
- **FR-016**: System MUST track notification delivery status (queued, sending, sent, delivered, failed) and retry failed deliveries up to 3 times with exponential backoff intervals: 1 minute (1st retry), 5 minutes (2nd retry), 15 minutes (3rd retry). **Retry trigger conditions**: Retry is triggered when `notification.status = 'failed'` AND `notification.retry_count < 3` AND `(now() - notification.queued_at) > backoff_interval` where backoff_interval is mapped from retry_count: {0: 60s, 1: 300s, 2: 900s}. After 3 failures, log to audit_log with ERROR severity and notify admin dashboard
- **FR-017**: System MUST prevent duplicate notifications when a single opportunity matches multiple subscriptions for the same user (consolidate into one notification listing all matching subscription names)
- **FR-032**: System MUST handle calendar invite failures by immediately falling back to email notification with attached .ics file. No retry attempts are made on calendar API failures to prevent delivery delays. The notification audit log MUST record the fallback event with original failure reason for monitoring.

**Opportunity Dashboard**:

- **FR-018**: Users MUST be able to view all discovered opportunities in a paginated list with default sorting by publication date descending
- **FR-019**: Users MUST be able to search opportunities by text query matching against tender title and publishing agency (full-text search)
- **FR-020**: Users MUST be able to filter opportunities by: source platform, publication date range, budget range, and status (active/inactive/converted)
- **FR-021**: System MUST display opportunity match scores for opportunities that matched the user's subscriptions
- **FR-031**: System MUST display validation-failed opportunities in the dashboard with a warning badge indicating data quality issues. Users MUST be able to click the badge to view the validation_errors array showing specific validation failure reasons (e.g., "missing deadline", "invalid budget format", "HTML structure mismatch"). Validation-failed opportunities remain visible but are clearly marked to prevent accidental usage.

**Opportunity Conversion**:

- **FR-022**: Users with "BidManager" role MUST be able to convert an opportunity to a bid project, creating a new bid_project record with opportunity metadata
- **FR-023**: System MUST update the opportunity status to "converted" and link it to the created bid project
- **FR-024**: System MUST prevent duplicate conversion by checking if an opportunity already has an associated bid project
- **FR-025**: System MUST trigger post-conversion workflows when opportunity converts to bid project:

  **Acceptance Criteria**:
  1. ✅ Create calendar entries for bid deadlines: T-3 days (document preparation reminder), T-1 day (submission deadline reminder)
  2. ✅ Assign default team members per RBAC rules: BidManager as project owner, Viewers inherited from subscription owner's team
  3. ✅ Initialize document checklist from tender requirements (extracted from opportunity.raw_content)
  4. ✅ All triggers complete within 5 seconds of conversion (p95 latency)
  5. ✅ Failed triggers logged to audit_log with ERROR severity + Sentry alert for administrator intervention

- **FR-026**: System MUST support conversion rollback with audit trail preservation:

  **Rollback Scope**:
  - ✅ Restore opportunity status to "new" (from "converted")
  - ✅ Soft delete created bid project record (set `deleted_at` timestamp, preserve record for audit)
  - ✅ Preserve notifications sent (maintain audit trail integrity per Constitution VI)
  - ✅ Preserve conversion attempt in audit_log (actor, timestamp, rollback reason)

  **Performance**: Rollback completes within 3 seconds (p95), operation is idempotent (safe to retry without side effects)

**Audit & Compliance**:

- **FR-027**: System MUST log all critical actions to audit_log table: opportunity_discovered, subscription_created/updated/deleted, opportunity_converted, aggregation_failed, notification_failed
- **FR-028**: System MUST retain opportunity records for 2 years with soft delete (status="archived") for compliance
- **FR-029**: System MUST retain subscription match records indefinitely for audit trail purposes
- **FR-030**: System MUST track aggregation failures with platform identifier, error details, and timestamp for monitoring and alerting

**Platform Monitoring**:

- **FR-031/FR-036** *(consolidated workshop decision 2025-10-31)*: Platform health monitoring system tracks metrics from each platform via scheduled Celery task running every **60 minutes**. Each execution: (1) determines platform health status using combined metrics (HTTP response time: healthy <3s, degraded 3-10s, failing >10s; opportunity extraction success rate: healthy ≥90%, degraded 50-89%, failing <50%; HTML structure validation: healthy all selectors found, degraded partial missing, failing critical missing), platform status = worst metric state; (2) records response times, HTML validation success, and consecutive failures to `platform_health_metrics` table for real-time alerting; (3) aggregates daily metrics to `platform_health_metrics_daily` for historical analysis. Time-series storage with 90-day retention for detailed metrics, 2-year retention for daily aggregates (min/max/avg per day). Monitoring runs independently of aggregation cycles to ensure continuous tracking even during platform downtime.

**RPA Automation**:

- **FR-032**: System MUST calculate RPA intervention queue priority score (0.0-1.0) using three weighted components: (1) timeout proximity = (1 - e^(-seconds_elapsed/60)) * 0.4, providing exponential urgency as 180-second timeout approaches, (2) deadline proximity = (1 - days_until_deadline/30) * 0.4 capped at 30 days, and (3) platform failure rate = (failures_24h / polls_24h) * 0.2. Total priority = timeout_component + deadline_component + failure_component.

  **Clock start definition** *(clarified 2025-10-17)*: `seconds_elapsed` begins counting from the moment `src/services/aggregation/orchestrator.py` marks the opportunity `status='validation-failed'` (after validation service detects failure per FR-031) and calls `rpa_intervention_queue.create(opportunity_id, paused_at=datetime.now())`. The orchestrator is responsible for both status transition and queue insertion. The 180-second timeout threshold represents the maximum acceptable delay before human intervention is required.

  **Timeout proximity formula** *(clarified 2025-10-17)*: Uses exponential function (1 - e^(-seconds_elapsed/60)) * 0.4 where the exponential decay provides progressive urgency escalation. At 60 seconds: ~0.252 urgency (63% of max), at 120 seconds: ~0.345 urgency (86% of max), at 180 seconds: ~0.380 urgency (95% of max). This ensures interventions approaching the 180-second timeout receive appropriately elevated priority while avoiding premature escalation for recent interventions.

**Subscription Analytics**:

- **FR-033**: System MUST calculate subscription match rate using time-window based formula: match_rate = (matches_in_period / opportunities_discovered_in_period) where period is configurable (daily/weekly/monthly). Default to 7-day rolling window for trend analysis *(clarified 2025-10-17)*. Display match rate as percentage (0-100%) with minimum 10 opportunities threshold before showing rate to prevent misleading low-sample statistics. **Threshold behavior** *(workshop decision 2025-10-31)*: System displays visual warning badge ("⚠️ 低匹配率") when match_rate <10% with ≥10 opportunities, providing user visibility for self-service optimization. **No automated actions** (auto-pause, admin notifications) - users retain full control over subscription lifecycle.

  **Scope clarification** *(clarified 2025-10-17)*: `opportunities_discovered_in_period` counts ALL opportunities discovered during the time window regardless of validation status (includes validation-failed opportunities). Rationale: Match rate measures subscription effectiveness at identifying relevant opportunities from the total pool, not just successfully validated ones. If a subscription consistently matches validation-failed opportunities, this indicates either overly broad subscription filters or systemic platform data quality issues that warrant investigation.

  **7-day rolling window definition**: Calculate match rate using opportunities discovered between `(now() - 7 days)` and `now()`, recalculated on each dashboard load or subscription view. This provides real-time trend visibility without requiring batch processing or scheduled updates.

**Budget Analysis**:

- **FR-034** *(workshop decision 2025-10-31: rule-based MVP)*: System MUST flag budget anomalies using statistical outlier detection with **3 severity tiers**: INFO (2σ < budget < 3σ, threshold: mean + 2×stddev), WARNING (3σ < budget < 5σ, threshold: mean + 3×stddev to mean + 5×stddev), CRITICAL (budget > 5σ, threshold: mean + 5×stddev). **Category definition**: `(region, procurement_type)` tuple for grouping. **Minimum sample size**: 30 opportunities per category required for statistical validity. **Calculation**: Batch processing during daily aggregation (not real-time), using rolling 90-day historical window. **User workflow**: Budget analysis dashboard displays flagged opportunities with visual severity indicators, category distribution statistics, and dismiss/false-positive marking capability. Statistical validation ensures only categories with sufficient data trigger alerts.

  **Example thresholds** *(added 2025-11-13 per analysis finding U003)*: For a category with mean budget 1M CNY and stddev 200K: INFO = 1.4M-1.6M CNY (2-3σ), WARNING = 1.6M-2M CNY (3-5σ), CRITICAL = >2M CNY (>5σ). Thresholds recalculated daily as historical data grows.

**ML Recommendations**:

- **FR-035** *(workshop decision 2025-10-31: rule-based MVP, ML deferred)*: System MUST provide opportunity recommendations using **rule-based priority scoring**:

  **MVP Formula**: `priority_score = (keyword_overlap × 0.6) + (historical_win_rate × 0.4)`

  Where:
  - `keyword_overlap`: 0.0-1.0 (matching subscription keywords / total subscription keywords)
  - `historical_win_rate`: 0.0-1.0 (user's win rate in this opportunity category over past 90 days, defaults to 0.3 for new categories)

  **Confidence Tiers**: 0.5-0.7 "Suggested", 0.7-0.85 "Recommended", 0.85+ "Highly Recommended". Suppress recommendations below 0.7 threshold.

  **Update Frequency**: After each aggregation run (30-minute intervals).

  **Explainability**: Display matching keywords + historical win rate + category statistics.

  **Post-MVP ML Enhancement** *(deferred to Phase 12)*: ML-based scoring requires separate specification with interface contract definition, training data requirements, A/B testing plan, and comprehensive test suite per Constitution I (Test-First Development). Current rule-based approach provides baseline for ML comparison.

**RPA Authentication Challenges**:

- **FR-038**: When a platform adapter encounters an authentication challenge requiring human intervention (2FA code, CAPTCHA, or login session expiration), the adapter MUST raise `AuthenticationException` with `intervention_required=True` and `challenge_type` (enum: '2fa'/'captcha'/'session_expired'). The aggregation orchestrator MUST catch this exception, create an RPA intervention session with `status='pending'`, and notify RPA operators via DingTalk within 1 minute. The intervention session MUST include: platform identifier, challenge type, encrypted session snapshot (storage_state), and 24-hour timeout. Platform adapters MUST detect authentication challenges via: (1) specific DOM selectors per platform (e.g., Guangdong ZFCG: `input[id*="verifyCode"]`), (2) HTTP authentication errors (401/403 with specific error codes), or (3) page title patterns indicating login pages. **Human review gate**: RPA intervention requires explicit human resolution before adapter resumes - system NEVER bypasses authentication challenges automatically.

### Key Entities

- **Opportunity**: Represents a tender opportunity discovered from external platforms. Key attributes: source_platform (enum), tender_title (text, searchable), publishing_agency (text), budget_min/max (decimal, nullable), publication_date (timestamp, indexed), deadline (timestamp, indexed), opportunity_url (URL), match_score (float 0.0-1.0), status (active/inactive/converted), raw_content (JSONB for original data), created_at/updated_at (timestamps). **Scale assumption**: Expected volume of 200K-500K opportunities after 1 year of operation based on national 4-platform coverage (CCGP, Shanghai ZFCG, Guangdong ZFCG, Beijing GGZY) with 30-minute aggregation intervals and high discovery rate. Indexing strategy and partition planning MUST accommodate this growth trajectory.

- **Subscription**: User's saved search criteria for automated alerts. Key attributes: owner_user_id (FK to User), name (string, user-defined), keywords (text array, min 1 element), regions (text array), budget_min/max (decimal, nullable), notification_channels (JSONB booleans for dingtalk/email/calendar), notification_frequency (TEXT: realtime/daily_digest/weekly_digest), is_active (boolean, default true), created_at, last_matched_at (timestamp, nullable). NOTE: digest_time configuration is stored at the user profile level (not per-subscription) as specified in FR-006 and FR-014.

- **Subscription Match**: Join table tracking which opportunities matched which subscriptions. Key attributes: subscription_id (FK), opportunity_id (FK), match_score (float 0.0-1.0), matched_at (timestamp), notified (boolean, tracks delivery). Composite primary key (subscription_id, opportunity_id)

- **Notification**: Tracks notification delivery for audit trail. Key attributes: recipient_user_id (FK to User), notification_type (opportunity_match/deadline_reminder/etc.), channel (email/IM/inbox/calendar), subject (string, max 200 chars), body (text), metadata (JSONB with opportunity_id/bid_project_id), queued_at, sent_at, delivered_at (timestamps), status (queued/sending/sent/delivered/failed), failure_reason (text, nullable), retry_count (integer). Transient entity retained for 90 days

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Users receive notifications for matching opportunities within 4 hours of publication on any supported platform (measured: median time from opportunity publication to notification delivery ≤ 4 hours for 95% of matches)

- **SC-002**: Daily digest emails are delivered at the user-specified time with 99% reliability (measured: percentage of digest emails delivered within 5 minutes of scheduled time ≥ 99%)

- **SC-003**: Duplicate opportunities across platforms are detected and consolidated with 95% accuracy (measured: deduplication rate ≥ 95%, calculated as 1 - (duplicate_opportunities_created / total_duplicates_published))

- **SC-004**: Users can create and manage subscriptions in under 2 minutes (measured: average time from subscription form load to successful save ≤ 120 seconds for 90% of users)

- **SC-005**: Opportunity search and filtering returns results instantly (measured: search query response time ≤ 500ms p95, dataset size ≤ 10,000 opportunities)

  **Performance Target Rationale** *(clarified 2025-11-11 per analysis finding I1)*: This 500ms p95 target is intentionally more relaxed than the constitution's <200ms p95 requirement for standard API endpoints (Section IV). Search operations involve complex PostgreSQL full-text search with `to_tsvector()`, multi-column JSONB filtering, and opportunistic budget range calculations. The 500ms target balances user experience (perceived as "instant" per UX research) with implementation complexity. Standard CRUD API endpoints (GET /opportunities/:id, POST /subscriptions) MUST still meet the <200ms p95 constitutional requirement.

- **SC-006**: Subscription matching completes processing all active subscriptions within 30 minutes of opportunity aggregation (measured: time from aggregation completion to all notifications queued ≤ 30 minutes for batches of ≤ 100 opportunities)

- **SC-007**: Notification delivery success rate meets 95% threshold (measured: percentage of notifications with status "delivered" or "sent" ≥ 95%, excluding permanent failures like invalid email addresses)

- **SC-008**: Users successfully convert opportunities to bid projects without data re-entry (measured: bid project creation time ≤ 10 seconds, 100% of opportunity metadata correctly transferred)
