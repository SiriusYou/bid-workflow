# Data Model: Opportunity Aggregation & Subscription System

**Feature**: 001-opportunity-aggregation-subscription
**Date**: 2025-10-18
**Schema Reference**: `docs/03-architecture/data-model/schema.sql` (lines 59-201)

## Entity Relationship Diagram

```text
┌─────────────────────────────────┐
│   platform_poll_state           │
│─────────────────────────────────│
│ platform (PK, UNIQUE)           │
│ last_successful_poll_timestamp  │
│ last_new_opportunity_timestamp  │◄─── Drives incremental polling
│ last_poll_status                │
│ poll_count_24h / failure_count  │
└─────────────────────────────────┘
           │
           │ polls discover
           ▼
┌─────────────────────────────────┐
│      opportunity                │
│─────────────────────────────────│
│ id (PK, UUID)                   │
│ source_platform (FK concept)    │
│ tender_title (indexed, FTS)     │
│ publishing_agency               │
│ budget_min / budget_max         │
│ publication_date (indexed DESC) │
│ deadline                        │
│ opportunity_url                 │
│ match_score (ML)                │
│ status (active/inactive/...)    │
│ validation_errors (TEXT[])      │
│ raw_content (JSONB)             │
│ deduplication_hash (indexed)    │◄─── Cross-platform dedup
│ converted_to_tender_id          │──┐
└─────────────────────────────────┘  │
           │                          │
           │ matched by               │
           ▼                          │
┌─────────────────────────────────┐  │
│      subscription               │  │
│─────────────────────────────────│  │
│ id (PK, UUID)                   │  │
│ user_id (FK to users)           │  │
│ keywords (TEXT[])               │  │ Links to tender workflow
│ regions (TEXT[])                │  │ (out of scope for this feature)
│ notification_channels (JSONB)   │  │
│ is_active                       │  │
│ created_at / updated_at         │  │
└─────────────────────────────────┘  │
                                     │
┌─────────────────────────────────┐  │
│   rpa_intervention_queue        │  │
│─────────────────────────────────│  │
│ id (PK, UUID)                   │  │
│ tender_id (can be -1)           │◄─┘
│ platform                        │
│ step                            │
│ input_type_required             │
│ paused_at / timeout_at          │◄─── 180s timeout window
│ priority_score (computed)       │◄─── FR-030 formula
│ status (active/timeout/resolved)│
│ screenshot_path / redis_key     │
└─────────────────────────────────┘
```

## Core Entities

### 1. Opportunity

**Purpose**: Represents a tender opportunity discovered from external platforms via aggregation.

**Semantic Distinction** (per schema.sql comment lines 55-57):

- `opportunity` = external tender discovered via aggregation (discovery domain)
- `tender` = internal bid project after go/no-go decision (bid workflow domain)
- Relationship: Opportunities can be converted to tenders (1:1 linkage via `converted_to_tender_id`)

**Attributes**:

| Field | Type | Constraints | Purpose |
|-------|------|-------------|---------|
| `id` | UUID | PK, NOT NULL, DEFAULT gen_random_uuid() | Unique identifier |
| `source_platform` | TEXT | NOT NULL, CHECK IN ('ccgp_central', 'shanghai_zfcg', 'guangdong_zfcg', 'beijing_ggzy') | Source platform identifier (4-platform baseline per FR-001) |
| `tender_title` | TEXT | NOT NULL | Tender title (indexed for full-text search) |
| `publishing_agency` | TEXT | NULLABLE | Publishing agency name |
| `budget_min` | NUMERIC | NULLABLE | Minimum budget estimate |
| `budget_max` | NUMERIC | NULLABLE | Maximum budget estimate |
| `budget_currency` | TEXT | NOT NULL, DEFAULT 'CNY' | Currency code |
| `publication_date` | TIMESTAMP | NOT NULL, INDEXED DESC | Publication timestamp (critical for incremental polling) |
| `deadline` | TIMESTAMP | NULLABLE | Submission deadline |
| `opportunity_url` | TEXT | NOT NULL | Source platform URL |
| `match_score` | REAL | NULLABLE, CHECK (0.0-1.0) | ML recommendation confidence (FR-035) |
| `status` | TEXT | NOT NULL, DEFAULT 'active', CHECK IN ('active', 'inactive', 'converted', 'validation_failed') | Lifecycle status |
| `validation_errors` | TEXT[] | NULLABLE | Validation failure reasons (FR-031) |
| `raw_content` | JSONB | NULLABLE | Original platform data for debugging |
| `deduplication_hash` | TEXT | NULLABLE, INDEXED | md5(normalized_title + agency + date) for cross-platform dedup |
| `converted_to_tender_id` | INTEGER | NULLABLE, FK to tender(id) | Links to internal bid project (User Story 6) |
| `created_at` | TIMESTAMP | NOT NULL, DEFAULT now() | Record creation timestamp |
| `updated_at` | TIMESTAMP | NOT NULL, DEFAULT now() | Last update timestamp |

**Indexes** (per schema.sql lines 81-86):

```sql
CREATE INDEX idx_opportunity_source_platform ON opportunity(source_platform);
CREATE INDEX idx_opportunity_publication_date ON opportunity(publication_date DESC);
CREATE INDEX idx_opportunity_status ON opportunity(status);
CREATE INDEX idx_opportunity_match_score ON opportunity(match_score DESC) WHERE match_score IS NOT NULL;
CREATE INDEX idx_opportunity_dedup_hash ON opportunity(deduplication_hash) WHERE deduplication_hash IS NOT NULL;
CREATE INDEX idx_opportunity_fulltext ON opportunity USING gin(to_tsvector('simple', tender_title || ' ' || COALESCE(publishing_agency, '')));
```

**Constraints**:

```sql
CONSTRAINT budget_min_lte_max CHECK (budget_min IS NULL OR budget_max IS NULL OR budget_min <= budget_max)
```

**Scale Assumption** (per FR-005 clarification):
Expected volume of 200K-500K opportunities after 1 year based on 4-platform national coverage with 30-minute aggregation intervals. Indexing strategy and partition planning must accommodate this growth trajectory.

---

### 2. Subscription

**Purpose**: User-defined filters for keyword/region-based opportunity matching with notification delivery.

**Attributes**:

| Field | Type | Constraints | Purpose |
|-------|------|-------------|---------|
| `id` | UUID | PK, NOT NULL, DEFAULT gen_random_uuid() | Unique identifier |
| `user_id` | UUID | NOT NULL, FK to users(id) | Subscription owner (RBAC: BidManager role) |
| `keywords` | TEXT[] | NOT NULL, CHECK (array_length > 0) | Keyword filters (AND logic within array) |
| `regions` | TEXT[] | NULLABLE | Geographic region filters (省/市 level) |
| `min_budget` | NUMERIC | NULLABLE | Minimum budget filter |
| `max_budget` | NUMERIC | NULLABLE | Maximum budget filter |
| `notification_channels` | JSONB | NOT NULL, DEFAULT '{"dingtalk": true, "email": true, "calendar": false}' | Delivery preferences (FR-006, FR-007, FR-008) |
| `notification_frequency` | TEXT | NOT NULL, DEFAULT 'realtime', CHECK IN ('realtime', 'daily_digest', 'weekly_digest') | Delivery frequency (User Story 2) |
| `is_active` | BOOLEAN | NOT NULL, DEFAULT true | Enable/disable subscription |
| `match_count_7d` | INTEGER | NOT NULL, DEFAULT 0 | Rolling 7-day match count for analytics (FR-033) |
| `last_match_at` | TIMESTAMP | NULLABLE | Most recent match timestamp |
| `created_at` | TIMESTAMP | NOT NULL, DEFAULT now() | Creation timestamp |
| `updated_at` | TIMESTAMP | NOT NULL, DEFAULT now() | Last update timestamp |

**Indexes**:

```sql
CREATE INDEX idx_subscription_user ON subscription(user_id) WHERE is_active = true;
CREATE INDEX idx_subscription_keywords ON subscription USING gin(keywords);
CREATE INDEX idx_subscription_match_count ON subscription(match_count_7d DESC) WHERE is_active = true;
```

**Business Rules**:

- User can create max 100 active subscriptions (UI enforcement)
- Keywords array must contain 1-10 terms (validation)
- Match rate calculation: `matches_7d / opportunities_discovered_7d * 100%` (FR-033)
- Minimum 10 opportunities threshold before displaying match rate (avoid misleading low-sample stats)

---

### 3. Platform Poll State

**Purpose**: Tracks incremental polling timestamps per platform to enable delta-based aggregation and avoid full-scan overhead.

**Attributes**:

| Field | Type | Constraints | Purpose |
|-------|------|-------------|---------|
| `id` | UUID | PK, NOT NULL, DEFAULT gen_random_uuid() | Unique identifier |
| `platform` | TEXT | NOT NULL, UNIQUE, CHECK IN (4 platforms) | Platform identifier |
| `last_successful_poll_timestamp` | TIMESTAMP | NULLABLE | Most recent successful poll completion time |
| `last_poll_attempt_timestamp` | TIMESTAMP | NULLABLE | Most recent poll attempt time (success or failure) |
| `last_poll_status` | TEXT | NOT NULL, DEFAULT 'success', CHECK IN ('success', 'failure', 'in_progress') | Poll outcome status |
| `last_poll_error` | TEXT | NULLABLE | Error message from most recent failed poll |
| `last_new_opportunity_timestamp` | TIMESTAMP | NULLABLE | Publication date of most recent opportunity discovered (drives delta queries) |
| `poll_count_24h` | INTEGER | NOT NULL, DEFAULT 0 | Rolling count reset daily by scheduled job (monitoring dashboards) |
| `failure_count_24h` | INTEGER | NOT NULL, DEFAULT 0 | Rolling failure count (triggers automatic reset per FR-037) |
| `health_status` | TEXT | NOT NULL, DEFAULT 'healthy', CHECK IN ('healthy', 'degraded', 'failing') | Combined metrics status (FR-029) |
| `response_time_ms` | INTEGER | NULLABLE | Last poll HTTP response time in milliseconds |
| `extraction_success_rate` | REAL | NULLABLE, CHECK (0.0-1.0) | Recent extraction success rate (90% healthy threshold) |
| `html_validation_status` | TEXT | NOT NULL, DEFAULT 'valid', CHECK IN ('valid', 'partial', 'invalid') | Selector validation result |
| `created_at` | TIMESTAMP | NOT NULL, DEFAULT now() | Record creation timestamp |
| `updated_at` | TIMESTAMP | NOT NULL, DEFAULT now() | Last update timestamp |

**Indexes**:

```sql
CREATE UNIQUE INDEX idx_platform_poll_state_platform ON platform_poll_state(platform);
CREATE INDEX idx_platform_poll_state_status ON platform_poll_state(last_poll_status, updated_at DESC);
CREATE INDEX idx_platform_poll_state_health ON platform_poll_state(health_status, updated_at DESC);
```

**Constraints**:

```sql
CONSTRAINT last_successful_before_attempt CHECK (
  last_successful_poll_timestamp IS NULL OR
  last_poll_attempt_timestamp IS NULL OR
  last_successful_poll_timestamp <= last_poll_attempt_timestamp
)
```

**Bootstrap Initialization** (per schema.sql lines 194-200):

```sql
INSERT INTO platform_poll_state (platform)
VALUES ('ccgp_central'), ('shanghai_zfcg'), ('guangdong_zfcg'), ('beijing_ggzy')
ON CONFLICT (platform) DO NOTHING;
```

**State Transitions**:

1. **Initial state**: `last_new_opportunity_timestamp = NULL` → triggers full scan
2. **After first poll**: `last_new_opportunity_timestamp = max(publication_date)` → enables delta queries
3. **Automatic reset** (FR-037): After 3 consecutive failures → `last_new_opportunity_timestamp = NULL` → full scan recovery
4. **Manual reset**: Admin dashboard override → `last_new_opportunity_timestamp = NULL`

**Health Status Calculation** (FR-029):

```python
def calculate_health_status(response_time_ms, success_rate, html_status):
    time_status = 'healthy' if response_time_ms < 3000 else 'degraded' if response_time_ms < 10000 else 'failing'
    rate_status = 'healthy' if success_rate >= 0.9 else 'degraded' if success_rate >= 0.5 else 'failing'
    html_status_map = {'valid': 'healthy', 'partial': 'degraded', 'invalid': 'failing'}

    # Worst-state aggregation (conservative approach)
    return max([time_status, rate_status, html_status_map[html_status]], key=STATUS_SEVERITY)
```

---

### 4. RPA Intervention Queue

**Purpose**: Persistent storage for RPA tasks paused for manual operator intervention (2FA, CAPTCHA). Complements Redis ephemeral state for session continuity.

**Attributes**:

| Field | Type | Constraints | Purpose |
|-------|------|-------------|---------|
| `id` | UUID | PK, NOT NULL, DEFAULT gen_random_uuid() | Unique identifier |
| `tender_id` | INTEGER | NOT NULL (can be -1 for pre-conversion opportunities) | Associated tender/opportunity ID |
| `platform` | TEXT | NOT NULL, CHECK IN (4 platforms) | Platform requiring intervention |
| `step` | TEXT | NOT NULL | RPA workflow step identifier (e.g., 'login', 'purchase', 'upload') |
| `input_type_required` | TEXT | NOT NULL, CHECK IN ('sms_code', 'captcha_solution', 'password', 'other') | Type of manual input needed |
| `paused_at` | TIMESTAMP | NOT NULL, DEFAULT now() | Intervention start timestamp |
| `timeout_at` | TIMESTAMP | NOT NULL | Hard timeout (exactly paused_at + 180s per FR-030) |
| `submission_deadline` | TIMESTAMP | NULLABLE | Tender submission deadline (for priority calculation) |
| `priority_score` | REAL | NOT NULL, CHECK (0.0-1.0) | Computed urgency score (FR-030 formula) |
| `status` | TEXT | NOT NULL, DEFAULT 'active', CHECK IN ('active', 'timeout', 'resolved') | Queue status |
| `operator_instructions` | TEXT | NULLABLE | Human-readable guidance for operator |
| `screenshot_path` | TEXT | NULLABLE | Path to RPA screenshot (debugging/context). **Retention**: 7-day S3 lifecycle policy, 100MB/platform/day quota. Auto-cleanup via S3 expiration rules. |
| `redis_key` | TEXT | NULLABLE | Corresponding Redis key `rpa_pause:{tender_id}` for cross-reference |
| `resolved_at` | TIMESTAMP | NULLABLE | Resolution timestamp |
| `resolved_by_user_id` | UUID | NULLABLE, FK to users(id) | Operator who resolved intervention |
| `operator_input_type` | TEXT | NULLABLE | Actual input type provided (may differ from requested) |
| `operator_notes` | TEXT | NULLABLE, CHECK (length <= 1000) | Operator notes (max 1000 chars) |
| `created_at` | TIMESTAMP | NOT NULL, DEFAULT now() | Record creation timestamp |

**Indexes**:

```sql
CREATE INDEX idx_rpa_intervention_tender ON rpa_intervention_queue(tender_id);
CREATE INDEX idx_rpa_intervention_platform ON rpa_intervention_queue(platform);
CREATE INDEX idx_rpa_intervention_status ON rpa_intervention_queue(status, paused_at DESC);
CREATE INDEX idx_rpa_intervention_active_timeout ON rpa_intervention_queue(timeout_at) WHERE status = 'active';
CREATE INDEX idx_rpa_intervention_priority ON rpa_intervention_queue(priority_score DESC, paused_at ASC) WHERE status = 'active';
```

**Constraints**:

```sql
CONSTRAINT timeout_exactly_180s CHECK (timeout_at = paused_at + INTERVAL '180 seconds')
CONSTRAINT resolved_requires_timestamps CHECK (
  (status = 'resolved' AND resolved_at IS NOT NULL AND resolved_by_user_id IS NOT NULL) OR
  (status != 'resolved' AND resolved_at IS NULL)
)
```

**Priority Score Calculation** (FR-030):

```python
import math

def calculate_priority_score(
    paused_at: datetime,
    timeout_at: datetime,
    submission_deadline: datetime | None,
    platform_failures_24h: int,
    platform_polls_24h: int
) -> float:
    # Component 1: Timeout proximity (40% weight) - exponential urgency
    seconds_elapsed = (datetime.now() - paused_at).total_seconds()
    timeout_proximity = (1 - math.exp(-seconds_elapsed / 60)) * 0.4

    # Component 2: Deadline proximity (40% weight) - linear urgency capped at 30 days
    if submission_deadline:
        days_until_deadline = (submission_deadline - datetime.now()).total_seconds() / 86400
        deadline_proximity = (1 - min(days_until_deadline, 30) / 30) * 0.4
    else:
        deadline_proximity = 0.0

    # Component 3: Platform failure rate (20% weight)
    failure_rate = (platform_failures_24h / platform_polls_24h) * 0.2 if platform_polls_24h > 0 else 0.0

    # Total priority (clamped to [0.0, 1.0])
    return min(1.0, timeout_proximity + deadline_proximity + failure_rate)
```

**Automatic Cleanup** (per schema.sql lines 166-174):

```sql
-- Scheduled daily to hard delete resolved/timeout interventions older than 30 days
CREATE OR REPLACE FUNCTION cleanup_old_rpa_interventions() RETURNS void AS $$
BEGIN
  DELETE FROM rpa_intervention_queue
  WHERE status IN ('resolved', 'timeout')
  AND created_at < now() - INTERVAL '30 days';
END;
$$ LANGUAGE plpgsql;
```

---

## Subscription Match (Derived Entity)

**Purpose**: Join table tracking which opportunities matched which subscriptions (denormalized for analytics).

**Attributes**:

| Field | Type | Constraints | Purpose |
|-------|------|-------------|---------|
| `id` | UUID | PK, NOT NULL, DEFAULT gen_random_uuid() | Unique identifier |
| `subscription_id` | UUID | NOT NULL, FK to subscription(id) ON DELETE CASCADE | Subscription reference |
| `opportunity_id` | UUID | NOT NULL, FK to opportunity(id) ON DELETE CASCADE | Opportunity reference |
| `matched_at` | TIMESTAMP | NOT NULL, DEFAULT now() | Match timestamp |
| `notified_at` | TIMESTAMP | NULLABLE | Notification delivery timestamp |
| `notification_status` | TEXT | NOT NULL, DEFAULT 'pending', CHECK IN ('pending', 'sent', 'failed') | Delivery status |

**Indexes**:

```sql
CREATE INDEX idx_subscription_match_subscription ON subscription_match(subscription_id, matched_at DESC);
CREATE INDEX idx_subscription_match_opportunity ON subscription_match(opportunity_id);
CREATE INDEX idx_subscription_match_pending ON subscription_match(notification_status, matched_at ASC) WHERE notification_status = 'pending';
```

**Unique Constraint**:

```sql
CREATE UNIQUE INDEX idx_subscription_match_unique ON subscription_match(subscription_id, opportunity_id);
```

---

## Platform Health Metrics (Time-Series Data)

**Purpose**: Historical platform performance tracking for trend analysis and capacity planning (FR-036).

**Attributes**:

| Field | Type | Constraints | Purpose |
|-------|------|-------------|---------|
| `id` | UUID | PK, NOT NULL, DEFAULT gen_random_uuid() | Unique identifier |
| `platform` | TEXT | NOT NULL, CHECK IN (4 platforms) | Platform identifier |
| `collected_at` | TIMESTAMP | NOT NULL, DEFAULT now(), INDEXED | Metric collection timestamp |
| `response_time_ms` | INTEGER | NOT NULL | HTTP response time in milliseconds |
| `extraction_success_rate` | REAL | NOT NULL, CHECK (0.0-1.0) | Extraction success rate |
| `html_validation_status` | TEXT | NOT NULL, CHECK IN ('valid', 'partial', 'invalid') | Selector validation result |
| `health_status` | TEXT | NOT NULL, CHECK IN ('healthy', 'degraded', 'failing') | Computed health status |
| `opportunities_discovered` | INTEGER | NOT NULL, DEFAULT 0 | Opportunities found in this poll |

**Indexes**:

```sql
CREATE INDEX idx_platform_metrics_platform ON platform_health_metrics(platform, collected_at DESC);
CREATE INDEX idx_platform_metrics_health ON platform_health_metrics(health_status, collected_at DESC);
```

**Retention Policy**:

- **Detailed metrics**: 90 days retention (per FR-036)
- **Daily aggregates**: 2 years retention (min/max/avg per day)

**Aggregation Query** (daily rollup):

```sql
-- Scheduled daily to aggregate detailed metrics
INSERT INTO platform_health_metrics_daily (platform, date, response_time_min, response_time_max, response_time_avg, ...)
SELECT
  platform,
  DATE(collected_at) as date,
  MIN(response_time_ms) as response_time_min,
  MAX(response_time_ms) as response_time_max,
  AVG(response_time_ms) as response_time_avg,
  AVG(extraction_success_rate) as avg_success_rate
FROM platform_health_metrics
WHERE collected_at >= CURRENT_DATE - INTERVAL '1 day'
  AND collected_at < CURRENT_DATE
GROUP BY platform, DATE(collected_at);
```

---

## Data Model Summary

**Core Tables**: 4 (opportunity, subscription, platform_poll_state, rpa_intervention_queue)
**Join Tables**: 1 (subscription_match)
**Time-Series Tables**: 2 (platform_health_metrics, platform_health_metrics_daily)

**Total Expected Growth**:

- **opportunity**: 200K-500K rows/year → partition at 500K threshold
- **subscription**: 5K-10K rows (50-100 subscriptions × 100 users)
- **platform_poll_state**: 4 rows (static per platform)
- **rpa_intervention_queue**: 100-500 rows/day → 30-day cleanup cycle
- **subscription_match**: 50K-100K rows/year (denormalized analytics)
- **platform_health_metrics**: 35K rows/year (4 platforms × 24 polls/day × 365 days) → 90-day retention
- **platform_health_metrics_daily**: 1.5K rows/year (4 platforms × 365 days) → 2-year retention

**Total Storage Estimate** (year 1):

- opportunity: ~500K rows × 2KB/row = ~1GB
- subscription_match: ~100K rows × 256B/row = ~25MB
- platform_health_metrics: ~35K rows × 512B/row = ~18MB
- **Total**: ~1.1GB (well within PostgreSQL single-table performance limits)
