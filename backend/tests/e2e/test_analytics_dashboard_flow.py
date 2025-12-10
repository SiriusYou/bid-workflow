"""E2E tests for analytics dashboards and RPA monitoring.

User Journey:
1. User navigates to analytics dashboards
2. Views platform health metrics (success rates, timeout rates)
3. Monitors RPA intervention queue with filtering
4. Analyzes subscription match rate KPIs
5. Reviews budget anomaly detection results

Test Coverage:
- FR-032: Platform health monitoring dashboard
- FR-034: Budget analysis dashboard with anomaly detection
- RPA intervention queue management
- Subscription analytics and match rate tracking

Note: These tests are marked with @pytest.mark.skip until frontend is implemented.
"""

import pytest
from playwright.async_api import Page, expect
import asyncio
import re

# Mark all tests in this file as skipped until frontend is available
pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skip(reason="Frontend not implemented - MVP scope deferred")
]


@pytest.mark.asyncio
async def test_platform_health_dashboard(page: Page):
    """Test platform health monitoring dashboard (FR-032).

    Journey:
    1. Navigate to platform health dashboard
    2. View aggregate health metrics
    3. Filter by platform and time range
    4. Drill down into platform-specific metrics
    5. Verify metric calculations (success rate, timeout rate, avg response time)

    Coverage: FR-032 (Platform health monitoring)
    """
    # Step 1: Navigate to platform health dashboard
    await page.goto("http://localhost:5173/analytics/platform-health")
    await expect(page).to_have_title(re.compile(r"Platform Health"))

    # Step 2: Verify aggregate metrics visible
    await expect(page.locator('.aggregate-metrics-card')).to_be_visible()

    # Verify key metrics displayed
    await expect(page.locator('.metric-success-rate')).to_be_visible()
    await expect(page.locator('.metric-timeout-rate')).to_be_visible()
    await expect(page.locator('.metric-avg-response-time')).to_be_visible()

    # Step 3: Filter by platform
    await page.click('select[name="platform_filter"]')
    await page.click('option:has-text("Shanghai ZFCG")')

    # Wait for metrics to update
    await page.wait_for_selector('.metric-card.updated', timeout=5000)

    # Verify platform-specific metrics
    platform_card = page.locator('.platform-card:has-text("Shanghai ZFCG")')
    await expect(platform_card).to_be_visible()

    # Step 4: Verify metric values
    # Success rate should be percentage (0-100%)
    success_rate = platform_card.locator('.success-rate-value')
    await expect(success_rate).to_be_visible()
    success_rate_text = await success_rate.text_content()
    assert "%" in success_rate_text  # Should display as percentage

    # Timeout rate
    timeout_rate = platform_card.locator('.timeout-rate-value')
    await expect(timeout_rate).to_be_visible()

    # Response time (in seconds)
    response_time = platform_card.locator('.avg-response-time-value')
    await expect(response_time).to_be_visible()
    response_time_text = await response_time.text_content()
    assert "s" in response_time_text or "ms" in response_time_text  # Time unit

    # Step 5: View platform health trend chart
    await platform_card.click()

    # Trend chart visible
    await expect(page.locator('.health-trend-chart')).to_be_visible()

    # Verify chart shows last 30 days by default
    await expect(page.locator('.chart-timerange-label')).to_contain_text("Last 30 Days")


@pytest.mark.asyncio
async def test_rpa_intervention_queue_dashboard(page: Page):
    """Test RPA intervention queue monitoring and management.

    Journey:
    1. Navigate to RPA intervention queue
    2. View pending interventions
    3. Filter by intervention type (auth challenge, timeout, manual submission)
    4. Sort by priority and creation time
    5. Drill into intervention details
    6. Resolve intervention manually

    Coverage: RPA intervention queue management, human-in-loop workflows
    """
    # Step 1: Navigate to RPA intervention queue
    await page.goto("http://localhost:5173/rpa/interventions")
    await expect(page).to_have_title(re.compile(r"RPA Interventions"))

    # Step 2: Verify queue list visible
    await expect(page.locator('.intervention-queue-list')).to_be_visible()

    # Verify pending interventions displayed
    interventions = page.locator('.intervention-card')
    count = await interventions.count()
    assert count > 0  # Should have at least some test interventions

    # Step 3: Filter by intervention type
    await page.click('select[name="intervention_type"]')
    await page.click('option:has-text("Authentication Challenge")')

    # Verify filtered results
    await page.wait_for_selector('.intervention-card.filtered', timeout=5000)

    # All visible interventions should be auth challenges
    auth_interventions = page.locator('.intervention-card:has-text("Auth Challenge")')
    auth_count = await auth_interventions.count()
    assert auth_count > 0

    # Step 4: Sort by priority (high to low)
    await page.click('button:has-text("Sort by Priority")')

    # First intervention should be high priority
    first_intervention = page.locator('.intervention-card').first
    await expect(first_intervention.locator('.priority-badge')).to_contain_text("High")

    # Step 5: Click on intervention to view details
    await first_intervention.click()

    # Detail modal appears
    await expect(page.locator('.intervention-detail-modal')).to_be_visible()

    # Verify intervention details
    await expect(page.locator('.intervention-platform')).to_be_visible()
    await expect(page.locator('.intervention-created-at')).to_be_visible()
    await expect(page.locator('.intervention-description')).to_be_visible()

    # Step 6: Resolve intervention manually
    # Enter resolution notes
    await page.fill('textarea[name="resolution_notes"]', "2FA completed manually, submission successful")

    # Mark as resolved
    await page.click('button:has-text("Mark as Resolved")')

    # Verify success notification
    await expect(page.locator('.ant-message-success')).to_contain_text("Intervention resolved")

    # Modal closes
    await expect(page.locator('.intervention-detail-modal')).not_to_be_visible()

    # Intervention removed from pending queue
    await expect(first_intervention).not_to_be_visible()


@pytest.mark.asyncio
async def test_subscription_match_rate_analytics(page: Page):
    """Test subscription analytics and match rate tracking.

    Journey:
    1. Navigate to subscription analytics dashboard
    2. View overall match rate metrics
    3. Analyze match rate by subscription
    4. View match rate trends over time
    5. Identify low-performing subscriptions

    Coverage: Subscription analytics, match rate KPIs
    """
    # Step 1: Navigate to subscription analytics
    await page.goto("http://localhost:5173/analytics/subscriptions")
    await expect(page).to_have_title(re.compile(r"Subscription Analytics"))

    # Step 2: Verify overall match rate displayed
    await expect(page.locator('.overall-match-rate')).to_be_visible()

    # Overall match rate percentage
    match_rate = page.locator('.match-rate-value')
    await expect(match_rate).to_be_visible()
    match_rate_text = await match_rate.text_content()
    assert "%" in match_rate_text

    # Step 3: View subscription-level match rates
    await expect(page.locator('.subscription-analytics-table')).to_be_visible()

    # Table should show subscription name, match count, total opportunities, match rate
    table_headers = page.locator('.analytics-table th')
    await expect(table_headers.nth(0)).to_contain_text("Subscription Name")
    await expect(table_headers.nth(1)).to_contain_text("Matches")
    await expect(table_headers.nth(2)).to_contain_text("Total Opportunities")
    await expect(table_headers.nth(3)).to_contain_text("Match Rate")

    # Step 4: Sort by match rate (low to high) to identify low performers
    await page.click('th:has-text("Match Rate")')  # Sort ascending

    # First row should be lowest match rate
    first_row = page.locator('.analytics-table tbody tr').first
    first_match_rate = await first_row.locator('td.match-rate-cell').text_content()
    # Parse percentage and verify it's a valid number
    assert "%" in first_match_rate

    # Step 5: Click on low-performing subscription to view details
    await first_row.click()

    # Detail panel appears
    await expect(page.locator('.subscription-detail-panel')).to_be_visible()

    # Verify match rate trend chart
    await expect(page.locator('.match-rate-trend-chart')).to_be_visible()

    # Suggestions for improvement
    await expect(page.locator('.improvement-suggestions')).to_be_visible()
    await expect(page.locator('.suggestion-item')).to_have_count_greater_than(0)


@pytest.mark.asyncio
async def test_budget_anomaly_detection_dashboard(page: Page):
    """Test budget analysis dashboard with anomaly detection (FR-034).

    Journey:
    1. Navigate to budget analysis dashboard
    2. View budget outlier detection results
    3. Filter by anomaly severity (critical, warning)
    4. Review anomaly details (z-score, deviation)
    5. Mark anomaly as reviewed/false positive

    Coverage: FR-034 (Budget anomaly detection dashboard)
    """
    # Step 1: Navigate to budget analysis dashboard
    await page.goto("http://localhost:5173/analytics/budget-anomalies")
    await expect(page).to_have_title(re.compile(r"Budget Analysis"))

    # Step 2: Verify anomaly detection results
    await expect(page.locator('.anomaly-detection-results')).to_be_visible()

    # Anomaly count summary
    await expect(page.locator('.anomaly-count-critical')).to_be_visible()
    await expect(page.locator('.anomaly-count-warning')).to_be_visible()

    # Step 3: Filter by critical anomalies only
    await page.check('input[name="filter_critical"]')
    await page.uncheck('input[name="filter_warning"]')

    # Wait for filtered results
    await page.wait_for_selector('.anomaly-card.critical', timeout=5000)

    # Verify only critical anomalies shown
    critical_anomalies = page.locator('.anomaly-card.critical')
    warning_anomalies = page.locator('.anomaly-card.warning')

    critical_count = await critical_anomalies.count()
    warning_count = await warning_anomalies.count()

    assert critical_count > 0  # Should have critical anomalies
    assert warning_count == 0  # Warnings filtered out

    # Step 4: Click on first critical anomaly
    first_anomaly = critical_anomalies.first
    await first_anomaly.click()

    # Anomaly detail modal
    await expect(page.locator('.anomaly-detail-modal')).to_be_visible()

    # Verify statistical details
    await expect(page.locator('.anomaly-z-score')).to_be_visible()
    await expect(page.locator('.anomaly-deviation')).to_be_visible()
    await expect(page.locator('.category-average')).to_be_visible()

    # Verify anomaly description
    await expect(page.locator('.anomaly-description')).to_contain_text("Budget significantly")

    # Step 5: Mark as reviewed
    await page.fill('textarea[name="review_notes"]', "Verified with procurement team, budget justified for specialized equipment")
    await page.click('button:has-text("Mark as Reviewed")')

    # Success notification
    await expect(page.locator('.ant-message-success')).to_contain_text("Anomaly marked as reviewed")

    # Anomaly badge updated
    await expect(first_anomaly.locator('.review-status-badge')).to_contain_text("Reviewed")


@pytest.mark.asyncio
async def test_analytics_date_range_filtering(page: Page):
    """Test date range filtering across all analytics dashboards.

    Journey:
    1. Navigate to platform health dashboard
    2. Apply custom date range filter
    3. Verify metrics update for selected range
    4. Switch to subscription analytics
    5. Verify date range filter persists across dashboards

    Coverage: Analytics date range filtering consistency
    """
    # Step 1: Navigate to platform health dashboard
    await page.goto("http://localhost:5173/analytics/platform-health")

    # Step 2: Click date range picker
    await page.click('.date-range-picker')

    # Select last 7 days
    await page.click('button:has-text("Last 7 Days")')

    # Verify date range applied
    await expect(page.locator('.date-range-label')).to_contain_text("Last 7 Days")

    # Metrics should update
    await page.wait_for_selector('.metric-card.updated', timeout=5000)

    # Step 3: Apply custom date range
    await page.click('.date-range-picker')
    await page.click('button:has-text("Custom Range")')

    # Pick dates (example: 2025-11-01 to 2025-11-15)
    await page.fill('input[name="start_date"]', "2025-11-01")
    await page.fill('input[name="end_date"]', "2025-11-15")
    await page.click('button:has-text("Apply")')

    # Verify custom range applied
    await expect(page.locator('.date-range-label')).to_contain_text("2025-11-01")
    await expect(page.locator('.date-range-label')).to_contain_text("2025-11-15")

    # Step 4: Navigate to subscription analytics
    await page.goto("http://localhost:5173/analytics/subscriptions")

    # Step 5: Verify date range filter persists
    await expect(page.locator('.date-range-label')).to_contain_text("2025-11-01")
    await expect(page.locator('.date-range-label')).to_contain_text("2025-11-15")

    # Subscription analytics should use same date range
    await expect(page.locator('.match-rate-trend-chart')).to_be_visible()
