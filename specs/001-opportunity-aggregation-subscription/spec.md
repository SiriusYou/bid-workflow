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
- **FR-002**: System MUST deduplicate opportunities across platforms using a composite hash of (normalized_title + publishing_agency + publication_date) to identify duplicates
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
- **FR-010**: System MUST calculate a match score (0.0-1.0) based on: keyword overlap (0.4 weight), region match (0.3 weight), budget range overlap (0.3 weight). **Budget range overlap calculation**: If subscription has budget_min and budget_max, calculate overlap as `overlap_amount = min(subscription.budget_max, opportunity.budget_max) - max(subscription.budget_min, opportunity.budget_min)`, then `budget_score = max(0, overlap_amount) / (subscription.budget_max - subscription.budget_min)`. If no overlap exists (ranges don't intersect), budget_score = 0. If subscription has no budget filter (both None), budget_score = 1.0 (neutral/full match). Total match_score = (keyword_score * 0.4) + (region_score * 0.3) + (budget_score * 0.3)
- **FR-011**: System MUST consider a subscription matched only if ALL specified criteria have non-zero matches (AND logic, not OR)
- **FR-012**: System MUST record each match in a subscription_matches table with subscription_id, opportunity_id, match_score, and matched_at timestamp

**Notification Delivery**:

- **FR-013**: System MUST send realtime notifications within 4 hours of subscription match creation timestamp (matched_at field in subscription_match table) for subscriptions with notification_frequency "realtime"
- **FR-014**: System MUST send digest notifications at the user-specified `digest_time` (default 08:00) for subscriptions with `notification_frequency` of `daily_digest` or `weekly_digest`, containing all opportunities matched since the last digest window
- **FR-015**: System MUST deliver notifications via email using Alibaba Cloud DirectMail and via IM using DingTalk API based on subscription channel preferences
- **FR-016**: System MUST track notification delivery status (queued, sending, sent, delivered, failed) and retry failed deliveries up to 3 times with exponential backoff intervals: 1 minute (1st retry), 5 minutes (2nd retry), 15 minutes (3rd retry). After 3 failures, log to audit_log with ERROR severity and notify admin dashboard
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

**Audit & Compliance**:

- **FR-025**: System MUST log all critical actions to audit_log table: opportunity_discovered, subscription_created/updated/deleted, opportunity_converted, aggregation_failed, notification_failed
- **FR-026**: System MUST retain opportunity records for 2 years with soft delete (status="archived") for compliance
- **FR-027**: System MUST retain subscription match records indefinitely for audit trail purposes
- **FR-028**: System MUST track aggregation failures with platform identifier, error details, and timestamp for monitoring and alerting

**Platform Monitoring**:

- **FR-029**: System MUST determine platform health status using combined metrics: (1) HTTP response time (healthy: <3s, degraded: 3-10s, failing: >10s or timeout), (2) opportunity extraction success rate (healthy: ≥90%, degraded: 50-89%, failing: <50%), and (3) HTML structure validation (healthy: all expected selectors found, degraded: partial selectors missing, failing: critical selectors missing). Platform status transitions to the worst state among the three metrics.
- **FR-036**: System MUST collect and store platform health metrics every 60 minutes for trend analysis and historical reporting. Store metrics in time-series optimized storage with 90-day retention for detailed metrics and 2-year retention for daily aggregates (min/max/avg per day). Metrics collection runs independently of aggregation cycles to ensure continuous monitoring even during platform downtime.

**RPA Automation**:

- **FR-030**: System MUST calculate RPA intervention queue priority score (0.0-1.0) using three weighted components: (1) timeout proximity = (1 - e^(-seconds_elapsed/60)) * 0.4, providing exponential urgency as 180-second timeout approaches, (2) deadline proximity = (1 - days_until_deadline/30) * 0.4 capped at 30 days, and (3) platform failure rate = (failures_24h / polls_24h) * 0.2. Total priority = timeout_component + deadline_component + failure_component. **Clock start definition**: `seconds_elapsed` begins counting from the moment the platform health monitor detects a validation failure (status transitions to "validation-failed" or "failed polls") and queues the RPA intervention request. The 180-second timeout threshold represents the maximum acceptable delay before human intervention is required.

**Subscription Analytics**:

- **FR-033**: System MUST calculate subscription match rate using time-window based formula: match_rate = (matches_in_period / opportunities_discovered_in_period) where period is configurable (daily/weekly/monthly). Default to 7-day rolling window for trend analysis. Display match rate as percentage (0-100%) with minimum 10 opportunities threshold before showing rate to prevent misleading low-sample statistics. **Scope clarification**: `opportunities_discovered_in_period` counts ALL opportunities discovered during the time window regardless of validation status (includes validation-failed opportunities). Rationale: Match rate measures subscription effectiveness at identifying relevant opportunities from the total pool, not just successfully validated ones. If a subscription consistently matches validation-failed opportunities, this indicates either overly broad subscription filters or systemic platform data quality issues that warrant investigation.

**Budget Analysis**:

- **FR-034**: System MUST flag budget anomalies when opportunity budget falls outside 2 standard deviations from the category mean. Calculate mean and standard deviation per tender_category based on rolling 90-day historical window (minimum 30 samples required). Flag opportunities with budget_min or budget_max outside the ±2σ range with severity: INFO (2-2.5σ), WARNING (2.5-3σ), CRITICAL (>3σ). Display flagged opportunities in budget analysis dashboard with visual indicators and category distribution statistics.

**ML Recommendations**:

- **FR-035**: System MUST display ML-powered opportunity recommendations only when model confidence score ≥0.7 (70%), providing balanced precision/recall tradeoff. Recommendations with confidence 0.7-0.79 display as "Suggested" tier, 0.8-0.89 as "Recommended" tier, and ≥0.9 as "Highly Recommended" tier. Each recommendation MUST include: confidence score, matching rationale (top 3 features), and model version identifier for audit trail. Suppress recommendations below 0.7 threshold to prevent low-quality suggestions.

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

- **SC-005**: Opportunity search and filtering returns results instantly (measured: search query response time ≤ 500ms for 95% of requests, dataset size ≤ 10,000 opportunities)

- **SC-006**: Subscription matching completes processing all active subscriptions within 30 minutes of opportunity aggregation (measured: time from aggregation completion to all notifications queued ≤ 30 minutes for batches of ≤ 100 opportunities)

- **SC-007**: Notification delivery success rate meets 95% threshold (measured: percentage of notifications with status "delivered" or "sent" ≥ 95%, excluding permanent failures like invalid email addresses)

- **SC-008**: Users successfully convert opportunities to bid projects without data re-entry (measured: bid project creation time ≤ 10 seconds, 100% of opportunity metadata correctly transferred)

## Clarifications

### Session 2025-10-17

- Q: How should platform health status be determined? → A: By combined metrics: response time + extraction success + HTML structure validation
- Q: How should the 40% timeout proximity component be calculated? → A: Exponential urgency: (1 - e^(-seconds_elapsed/60)) * 0.4
- Q: What happens to validation-failed opportunities? → A: Displayed in dashboard with warning badge, clickable to view validation errors
- Q: What happens when calendar invite delivery fails? → A: Immediate fallback to email, no retry of calendar API
- Q: What is the expected opportunity volume after 1 year of operation? → A: 200K-500K opportunities (national coverage, high discovery rate)
- Q: How should subscription match rate be calculated? → A: Matches this period / opportunities discovered this period (time-window based)
- Q: What constitutes a budget anomaly requiring review? → A: Budget outside 2 standard deviations from category mean (statistical)
- Q: What minimum ML confidence score should trigger recommendation display? → A: ≥0.7 (70%) - balanced precision/recall tradeoff
- Q: How often should platform health metrics be collected? → A: Every 60 minutes - reduces storage, sufficient for trend analysis
- Q: When should last_new_opportunity_timestamp be reset to trigger full scan? → A: After 3 consecutive failed polls (automatic failure recovery)
