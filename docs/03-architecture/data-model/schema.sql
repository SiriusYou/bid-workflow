-- ============================================================
-- LEGACY EXAMPLE SCHEMA (COMMENTED OUT - For reference only)
-- ============================================================
-- NOTE: This is an early prototype schema kept for documentation purposes.
-- The actual implementation uses the schemas defined below.
--
-- Terminology note: In the legacy schema, "tender" refers to bid projects.
-- The current schema uses:
--   - "opportunity" table for external tenders discovered via aggregation
--   - "bid_project" table for post-conversion projects (defined below)
-- ============================================================
/*
CREATE TABLE tender (
  id SERIAL PRIMARY KEY,
  source TEXT,
  title TEXT NOT NULL,
  budget_estimate NUMERIC,
  deadline TIMESTAMP,
  status TEXT
);
CREATE TABLE requirement (
  id SERIAL PRIMARY KEY,
  tender_id INT REFERENCES tender(id),
  type TEXT,
  score_point TEXT
);
CREATE TABLE decision (
  id SERIAL PRIMARY KEY,
  tender_id INT REFERENCES tender(id),
  verdict TEXT,
  score NUMERIC,
  risks TEXT
);
CREATE TABLE budget (
  id SERIAL PRIMARY KEY,
  tender_id INT REFERENCES tender(id),
  version TEXT,
  total NUMERIC,
  margin NUMERIC
);
CREATE TABLE document (
  id SERIAL PRIMARY KEY,
  tender_id INT REFERENCES tender(id),
  type TEXT,
  path TEXT,
  version TEXT
);
CREATE TABLE submission (
  id SERIAL PRIMARY KEY,
  tender_id INT REFERENCES tender(id),
  channel TEXT,
  receipt_no TEXT,
  status TEXT
);
CREATE TABLE audit_log (
  id SERIAL PRIMARY KEY,
  actor TEXT,
  action TEXT,
  target TEXT,
  at TIMESTAMP DEFAULT now()
);
*/

-- ============================================================
-- OPPORTUNITY TABLE (Discovery/Aggregation Domain)
-- ============================================================
-- Semantic distinction: opportunity = external tender discovered via aggregation
--                      bid_project = internal project after go/no-go decision (post-conversion)
-- Relationship: Opportunities can be converted to bid_projects (1:1 linkage via FR-022)

CREATE TABLE opportunity (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  source_platform TEXT NOT NULL CHECK (source_platform IN ('ccgp_central', 'shanghai_zfcg', 'guangdong_zfcg', 'beijing_ggzy')),
  tender_title TEXT NOT NULL,
  publishing_agency TEXT,
  budget_min NUMERIC NULL,
  budget_max NUMERIC NULL,
  budget_currency TEXT NOT NULL DEFAULT 'CNY',
  publication_date TIMESTAMP NOT NULL,
  deadline TIMESTAMP NULL,
  opportunity_url TEXT NOT NULL,
  match_score REAL NULL CHECK (match_score >= 0.0 AND match_score <= 1.0),
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'inactive', 'converted', 'validation_failed')),
  validation_errors TEXT[] NULL,
  raw_content JSONB NULL,
  deduplication_hash TEXT NULL,
  converted_to_bid_project_id UUID NULL,  -- FK added later to avoid circular dependency
  created_at TIMESTAMP NOT NULL DEFAULT now(),
  updated_at TIMESTAMP NOT NULL DEFAULT now(),
  CONSTRAINT budget_min_lte_max CHECK (budget_min IS NULL OR budget_max IS NULL OR budget_min <= budget_max)
);

CREATE INDEX idx_opportunity_source_platform ON opportunity(source_platform);
CREATE INDEX idx_opportunity_publication_date ON opportunity(publication_date DESC);
CREATE INDEX idx_opportunity_status ON opportunity(status);
CREATE INDEX idx_opportunity_match_score ON opportunity(match_score DESC) WHERE match_score IS NOT NULL;
CREATE INDEX idx_opportunity_dedup_hash ON opportunity(deduplication_hash) WHERE deduplication_hash IS NOT NULL;
CREATE INDEX idx_opportunity_fulltext ON opportunity USING gin(to_tsvector('simple', tender_title || ' ' || COALESCE(publishing_agency, '')));

COMMENT ON TABLE opportunity IS 'External tender opportunities discovered via platform aggregation (discovery domain)';
COMMENT ON COLUMN opportunity.source_platform IS '4-platform baseline: CCGP, Shanghai ZFCG, Guangdong ZFCG, Beijing GGZY (per spec.md FR-001)';
COMMENT ON COLUMN opportunity.deduplication_hash IS 'Composite hash: md5(normalized_title + publishing_agency + publication_date) for cross-platform deduplication';
COMMENT ON COLUMN opportunity.converted_to_bid_project_id IS 'Links to bid_project created from this opportunity (per spec.md FR-022, User Story 6)';
COMMENT ON COLUMN opportunity.validation_errors IS 'Human-readable validation failure reasons when status=validation_failed';

-- Reverse linkage to bid_project table handled via bid_project.conversion_source_id (per FR-026 rollback support)

-- ============================================================
-- BID PROJECT TABLE (Execution/Project Management Domain)
-- ============================================================
-- Active bidding effort converted from an opportunity (post-conversion per FR-022)

CREATE TABLE bid_project (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  opportunity_id UUID NULL REFERENCES opportunity(id),  -- Nullable if manual creation
  project_title TEXT NOT NULL,
  tender_source_url TEXT NULL,
  budget NUMERIC NULL,
  budget_currency TEXT NOT NULL DEFAULT 'CNY',
  clarification_deadline TIMESTAMP NULL,
  submission_deadline TIMESTAMP NOT NULL,
  bid_opening_date TIMESTAMP NULL,
  status TEXT NOT NULL DEFAULT 'screening' CHECK (status IN ('screening', 'preparation', 'review', 'submission_pending', 'submitted', 'archived')),
  assigned_bid_manager_id UUID NOT NULL,  -- FK to users table (enforced at application level)
  team_member_ids UUID[] NULL,  -- Array of user IDs (enforced at application level)
  deleted_at TIMESTAMP NULL,  -- Soft delete for rollback support (per FR-026)
  conversion_source_id UUID NULL REFERENCES opportunity(id),  -- For rollback tracking (per FR-026)
  created_at TIMESTAMP NOT NULL DEFAULT now(),
  updated_at TIMESTAMP NOT NULL DEFAULT now(),
  -- NOTE: "Deadline must be future" validation enforced at application layer per FR-024,
  --       not in schema, to allow historical data import and testing scenarios
  CONSTRAINT bid_project_clarification_before_submission CHECK (
    clarification_deadline IS NULL OR clarification_deadline < submission_deadline
  ),
  CONSTRAINT bid_project_opening_after_submission CHECK (
    bid_opening_date IS NULL OR bid_opening_date > submission_deadline
  )
);

CREATE INDEX idx_bid_project_opportunity ON bid_project(opportunity_id) WHERE opportunity_id IS NOT NULL;
CREATE INDEX idx_bid_project_status ON bid_project(status, updated_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX idx_bid_project_submission_deadline ON bid_project(submission_deadline ASC) WHERE status IN ('screening', 'preparation', 'review', 'submission_pending') AND deleted_at IS NULL;
CREATE INDEX idx_bid_project_clarification_deadline ON bid_project(clarification_deadline ASC) WHERE clarification_deadline IS NOT NULL AND status IN ('screening', 'preparation') AND deleted_at IS NULL;
CREATE INDEX idx_bid_project_manager ON bid_project(assigned_bid_manager_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_bid_project_conversion_source ON bid_project(conversion_source_id) WHERE conversion_source_id IS NOT NULL;
CREATE INDEX idx_bid_project_active ON bid_project(created_at DESC) WHERE deleted_at IS NULL;

COMMENT ON TABLE bid_project IS 'Active bidding effort converted from opportunity (execution domain, post-conversion per FR-022)';
COMMENT ON COLUMN bid_project.opportunity_id IS 'Source opportunity (nullable for manually created projects)';
COMMENT ON COLUMN bid_project.deleted_at IS 'Soft delete timestamp for rollback support (per FR-026), preserves audit trail';
COMMENT ON COLUMN bid_project.conversion_source_id IS 'Tracks original opportunity for rollback operation (per FR-026), enables restoration';
COMMENT ON COLUMN bid_project.status IS 'State machine: screening → preparation → review → submission_pending → submitted → archived';
COMMENT ON COLUMN bid_project.team_member_ids IS 'Array of user UUIDs with project access (RBAC enforcement at application level)';

-- Add FK constraint from opportunity to bid_project (circular dependency resolution)
ALTER TABLE opportunity ADD CONSTRAINT fk_opportunity_bid_project
  FOREIGN KEY (converted_to_bid_project_id) REFERENCES bid_project(id);

-- ============================================================
-- NEW ENTITIES FOR OPPORTUNITY AGGREGATION ENHANCEMENTS (2025-10-17)
-- ============================================================

-- 平台轮询状态表: 追踪增量轮询时间戳以支持 delta-based 聚合
CREATE TABLE platform_poll_state (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  platform TEXT NOT NULL UNIQUE CHECK (platform IN ('ccgp_central', 'shanghai_zfcg', 'guangdong_zfcg', 'beijing_ggzy')),
  last_successful_poll_timestamp TIMESTAMP NULL,
  last_poll_attempt_timestamp TIMESTAMP NULL,
  last_poll_status TEXT NOT NULL DEFAULT 'success' CHECK (last_poll_status IN ('success', 'failure', 'in_progress')),
  last_poll_error TEXT NULL,
  last_new_opportunity_timestamp TIMESTAMP NULL,
  poll_count_24h INTEGER NOT NULL DEFAULT 0,
  failure_count_24h INTEGER NOT NULL DEFAULT 0,
  consecutive_failure_count INTEGER NOT NULL DEFAULT 0,
  health_status TEXT NOT NULL DEFAULT 'healthy' CHECK (health_status IN ('healthy', 'degraded', 'failing')),
  response_time_ms INTEGER NULL,
  extraction_success_rate REAL NULL CHECK (extraction_success_rate >= 0.0 AND extraction_success_rate <= 1.0),
  html_validation_status TEXT NOT NULL DEFAULT 'valid' CHECK (html_validation_status IN ('valid', 'partial', 'invalid')),
  created_at TIMESTAMP NOT NULL DEFAULT now(),
  updated_at TIMESTAMP NOT NULL DEFAULT now(),
  CONSTRAINT last_successful_before_attempt CHECK (
    last_successful_poll_timestamp IS NULL OR
    last_poll_attempt_timestamp IS NULL OR
    last_successful_poll_timestamp <= last_poll_attempt_timestamp
  )
);

CREATE UNIQUE INDEX idx_platform_poll_state_platform ON platform_poll_state(platform);
CREATE INDEX idx_platform_poll_state_status ON platform_poll_state(last_poll_status, updated_at DESC);
CREATE INDEX idx_platform_poll_state_health ON platform_poll_state(health_status, updated_at DESC);

COMMENT ON TABLE platform_poll_state IS 'Tracks incremental polling timestamps per platform to avoid full-scan overhead';
COMMENT ON COLUMN platform_poll_state.last_new_opportunity_timestamp IS 'Publication date of most recent opportunity discovered, used for delta queries';
COMMENT ON COLUMN platform_poll_state.poll_count_24h IS 'Rolling count reset daily by scheduled job, for monitoring dashboards';
COMMENT ON COLUMN platform_poll_state.consecutive_failure_count IS 'Sequential failure counter for FR-037: triggers automatic full-scan reset after 3 consecutive poll failures, resets to 0 on any successful poll';
COMMENT ON COLUMN platform_poll_state.health_status IS 'Combined metrics status (FR-029): worst-state aggregation from response_time (healthy <3s, degraded 3-10s, failing >10s), extraction_success_rate (healthy ≥90%, degraded 50-89%, failing <50%), and HTML validation';
COMMENT ON COLUMN platform_poll_state.response_time_ms IS 'Last poll HTTP response time in milliseconds';
COMMENT ON COLUMN platform_poll_state.extraction_success_rate IS 'Recent extraction success rate (0.0-1.0), 90% threshold for healthy status';
COMMENT ON COLUMN platform_poll_state.html_validation_status IS 'Selector validation result for platform HTML structure stability';

-- RPA 人工干预队列: 持久化存储需要操作员介入的 RPA 任务 (2FA, CAPTCHA 等)
CREATE TABLE rpa_intervention_queue (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  bid_project_id UUID NULL,  -- NULL for pre-conversion opportunities, UUID for post-conversion bid projects
  platform TEXT NOT NULL CHECK (platform IN ('ccgp_central', 'shanghai_zfcg', 'guangdong_zfcg', 'beijing_ggzy')),
  step TEXT NOT NULL,
  input_type_required TEXT NOT NULL CHECK (input_type_required IN ('sms_code', 'captcha_solution', 'password', 'other')),
  paused_at TIMESTAMP NOT NULL DEFAULT now(),
  timeout_at TIMESTAMP NOT NULL,  -- Exactly paused_at + 180 seconds
  submission_deadline TIMESTAMP NULL,
  priority_score REAL NOT NULL CHECK (priority_score >= 0.0 AND priority_score <= 1.0),
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'timeout', 'resolved')),
  operator_instructions TEXT NULL,
  screenshot_path TEXT NULL,
  redis_key TEXT NULL,
  resolved_at TIMESTAMP NULL,
  resolved_by_user_id UUID NULL,  -- FK to users table (not enforced here)
  operator_input_type TEXT NULL,
  operator_notes TEXT NULL CHECK (length(operator_notes) <= 1000),
  created_at TIMESTAMP NOT NULL DEFAULT now(),
  CONSTRAINT timeout_exactly_180s CHECK (timeout_at = paused_at + INTERVAL '180 seconds'),
  CONSTRAINT resolved_requires_timestamps CHECK (
    (status = 'resolved' AND resolved_at IS NOT NULL AND resolved_by_user_id IS NOT NULL) OR
    (status != 'resolved' AND resolved_at IS NULL)
  )
);

CREATE INDEX idx_rpa_intervention_bid_project ON rpa_intervention_queue(bid_project_id) WHERE bid_project_id IS NOT NULL;
CREATE INDEX idx_rpa_intervention_platform ON rpa_intervention_queue(platform);
CREATE INDEX idx_rpa_intervention_status ON rpa_intervention_queue(status, paused_at DESC);
CREATE INDEX idx_rpa_intervention_active_timeout ON rpa_intervention_queue(timeout_at) WHERE status = 'active';
CREATE INDEX idx_rpa_intervention_priority ON rpa_intervention_queue(priority_score DESC, paused_at ASC) WHERE status = 'active';

COMMENT ON TABLE rpa_intervention_queue IS 'Persistent storage for RPA tasks paused for manual operator intervention (2FA, CAPTCHA), complements Redis ephemeral state';
COMMENT ON COLUMN rpa_intervention_queue.bid_project_id IS 'NULL for pre-conversion opportunities, UUID for post-conversion bid projects';
COMMENT ON COLUMN rpa_intervention_queue.priority_score IS 'Urgency score (0.0-1.0) from timeout proximity (40%), deadline proximity (40%), platform failure rate (20%)';
COMMENT ON COLUMN rpa_intervention_queue.redis_key IS 'Corresponding Redis key (rpa_pause:{bid_project_id}) for cross-reference';

-- 自动清理旧的已解决干预记录 (保留30天)
CREATE OR REPLACE FUNCTION cleanup_old_rpa_interventions() RETURNS void AS $$
BEGIN
  DELETE FROM rpa_intervention_queue
  WHERE status IN ('resolved', 'timeout')
  AND created_at < now() - INTERVAL '30 days';
END;
$$ LANGUAGE plpgsql;

COMMENT ON FUNCTION cleanup_old_rpa_interventions IS 'Scheduled daily to hard delete resolved/timeout interventions older than 30 days';

-- NOTE: The legacy 'tender' table (lines 13-61) is for reference only.
-- Actual validation_errors support is built into the opportunity table (line 84).
-- If migrating from legacy schema, the bid_project table (per entities.md) should be
-- used for post-conversion project management instead of the legacy 'tender' table.

-- 初始化平台轮询状态 (仅插入不存在的记录)
INSERT INTO platform_poll_state (platform)
VALUES
  ('ccgp_central'),
  ('shanghai_zfcg'),
  ('guangdong_zfcg'),
  ('beijing_ggzy')
ON CONFLICT (platform) DO NOTHING;

-- ============================================================
-- SUBSCRIPTION MANAGEMENT (FR-005, FR-033)
-- ============================================================

-- 订阅表: 用户定义的关键词/地区过滤器,用于机会匹配和通知投递
CREATE TABLE subscription (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  owner_user_id UUID NOT NULL,  -- FK to users(id) - RBAC: BidManager role
  name TEXT NULL,  -- User-friendly subscription name (optional)
  keywords TEXT[] NOT NULL CHECK (array_length(keywords, 1) BETWEEN 1 AND 10),
  regions TEXT[] NULL,
  min_budget NUMERIC NULL,
  max_budget NUMERIC NULL,
  notification_channels JSONB NOT NULL DEFAULT '{"dingtalk": true, "email": true, "calendar": false}'::jsonb,
  notification_frequency TEXT NOT NULL DEFAULT 'realtime' CHECK (notification_frequency IN ('realtime', 'daily_digest', 'weekly_digest')),
  is_active BOOLEAN NOT NULL DEFAULT true,
  match_count_7d INTEGER NOT NULL DEFAULT 0,
  last_match_at TIMESTAMP NULL,
  created_at TIMESTAMP NOT NULL DEFAULT now(),
  updated_at TIMESTAMP NOT NULL DEFAULT now()
);

CREATE INDEX idx_subscription_user ON subscription(owner_user_id) WHERE is_active = true;
CREATE INDEX idx_subscription_keywords ON subscription USING gin(keywords);
CREATE INDEX idx_subscription_match_count ON subscription(match_count_7d DESC) WHERE is_active = true;

COMMENT ON TABLE subscription IS 'User-defined keyword/region filters for opportunity matching with notification delivery (FR-005)';
COMMENT ON COLUMN subscription.keywords IS 'Keyword filters with AND logic within array, 1-10 terms allowed';
COMMENT ON COLUMN subscription.match_count_7d IS 'Rolling 7-day match count for analytics dashboard (FR-033)';
COMMENT ON COLUMN subscription.notification_channels IS 'Delivery preferences: {dingtalk, email, calendar} per FR-006/FR-007/FR-008';

-- 订阅匹配表: 连接机会和订阅的关联表 (反范式化用于分析)
CREATE TABLE subscription_match (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  subscription_id UUID NOT NULL REFERENCES subscription(id) ON DELETE CASCADE,
  opportunity_id UUID NOT NULL REFERENCES opportunity(id) ON DELETE CASCADE,
  matched_at TIMESTAMP NOT NULL DEFAULT now(),
  notified_at TIMESTAMP NULL,
  notification_status TEXT NOT NULL DEFAULT 'pending' CHECK (notification_status IN ('pending', 'sent', 'failed'))
);

CREATE INDEX idx_subscription_match_subscription ON subscription_match(subscription_id, matched_at DESC);
CREATE INDEX idx_subscription_match_opportunity ON subscription_match(opportunity_id);
CREATE INDEX idx_subscription_match_pending ON subscription_match(notification_status, matched_at ASC) WHERE notification_status = 'pending';
CREATE UNIQUE INDEX idx_subscription_match_unique ON subscription_match(subscription_id, opportunity_id);

COMMENT ON TABLE subscription_match IS 'Join table tracking opportunity-subscription matches for analytics (denormalized for FR-033 match rate calculation)';
COMMENT ON COLUMN subscription_match.notification_status IS 'Delivery tracking: pending → sent/failed';

-- ============================================================
-- PLATFORM HEALTH MONITORING (FR-036)
-- ============================================================

-- 平台健康指标表: 历史性能追踪用于趋势分析和容量规划
CREATE TABLE platform_health_metrics (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  platform TEXT NOT NULL CHECK (platform IN ('ccgp_central', 'shanghai_zfcg', 'guangdong_zfcg', 'beijing_ggzy')),
  collected_at TIMESTAMP NOT NULL DEFAULT now(),
  response_time_ms INTEGER NOT NULL,
  extraction_success_rate REAL NOT NULL CHECK (extraction_success_rate >= 0.0 AND extraction_success_rate <= 1.0),
  html_validation_status TEXT NOT NULL CHECK (html_validation_status IN ('valid', 'partial', 'invalid')),
  health_status TEXT NOT NULL CHECK (health_status IN ('healthy', 'degraded', 'failing')),
  opportunities_discovered INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX idx_platform_metrics_platform ON platform_health_metrics(platform, collected_at DESC);
CREATE INDEX idx_platform_metrics_health ON platform_health_metrics(health_status, collected_at DESC);

COMMENT ON TABLE platform_health_metrics IS 'Time-series platform performance tracking for trend analysis and capacity planning (FR-036)';
COMMENT ON COLUMN platform_health_metrics.health_status IS 'Combined metric status from response_time (healthy <3s, degraded 3-10s, failing >10s), success_rate (healthy ≥90%, degraded 50-89%, failing <50%), and HTML validation';

-- 平台健康指标日聚合表: 2年保留的压缩数据
CREATE TABLE platform_health_metrics_daily (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  platform TEXT NOT NULL CHECK (platform IN ('ccgp_central', 'shanghai_zfcg', 'guangdong_zfcg', 'beijing_ggzy')),
  date DATE NOT NULL,
  response_time_min INTEGER NOT NULL,
  response_time_max INTEGER NOT NULL,
  response_time_avg INTEGER NOT NULL,
  avg_success_rate REAL NOT NULL CHECK (avg_success_rate >= 0.0 AND avg_success_rate <= 1.0),
  total_opportunities_discovered INTEGER NOT NULL DEFAULT 0,
  CONSTRAINT platform_metrics_daily_unique UNIQUE (platform, date)
);

CREATE INDEX idx_platform_metrics_daily_platform ON platform_health_metrics_daily(platform, date DESC);

COMMENT ON TABLE platform_health_metrics_daily IS 'Daily aggregated platform metrics with 2-year retention (FR-036 retention policy)';
COMMENT ON COLUMN platform_health_metrics_daily.date IS 'Aggregation date (UTC)';

-- 自动清理旧的详细指标 (保留90天)
CREATE OR REPLACE FUNCTION cleanup_old_platform_metrics() RETURNS void AS $$
BEGIN
  DELETE FROM platform_health_metrics
  WHERE collected_at < now() - INTERVAL '90 days';
END;
$$ LANGUAGE plpgsql;

COMMENT ON FUNCTION cleanup_old_platform_metrics IS 'Scheduled daily to hard delete detailed metrics older than 90 days (FR-036 retention policy)';

