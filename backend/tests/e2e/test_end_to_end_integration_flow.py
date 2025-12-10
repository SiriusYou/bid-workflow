"""E2E tests for complete end-to-end system integration workflows.

User Journey:
1. Complete opportunity lifecycle from ingestion to analytics
2. Multi-platform aggregation with deduplication and matching
3. Notification-driven action workflows

Test Coverage:
- Complete system integration across all domains
- Multi-platform opportunity aggregation and deduplication
- Notification delivery to user action workflows
- Cross-service data consistency and integrity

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
async def test_complete_opportunity_lifecycle(page: Page):
    """Test complete opportunity lifecycle from ingestion to analytics.

    Journey:
    1. Platform aggregation ingests new opportunity
    2. Subscription matching triggers notification
    3. User receives notification and views opportunity
    4. User converts opportunity to tender
    5. RPA submits tender to platform
    6. System tracks metrics in analytics dashboard

    Coverage: End-to-end integration across all system domains
    """
    # Step 1: Simulate platform aggregation (background job)
    # In real scenario, this would be triggered by scheduler
    # For E2E test, we navigate to admin panel to trigger manual aggregation
    await page.goto("http://localhost:5173/admin/platform-aggregation")

    # Trigger manual aggregation for Shanghai ZFCG platform
    await page.click('button:has-text("Trigger Manual Aggregation")')
    await page.select_option('select[name="platform"]', "shanghai_zfcg")
    await page.click('button[type="submit"]:has-text("Run Aggregation")')

    # Wait for aggregation to complete
    await expect(page.locator('.ant-message-success')).to_contain_text("Aggregation completed", timeout=30000)

    # Verify opportunity count increased
    opportunity_count = page.locator('.aggregation-result .opportunity-count')
    await expect(opportunity_count).to_be_visible()
    count_text = await opportunity_count.text_content()
    assert int(count_text) > 0  # Should have at least one new opportunity

    # Step 2: Navigate to opportunities dashboard
    await page.goto("http://localhost:5173/opportunities")

    # Verify new opportunity visible in list
    new_opportunity = page.locator('.opportunity-card').first
    await expect(new_opportunity).to_be_visible()

    # Click on opportunity to view details
    opportunity_title = await new_opportunity.locator('.opportunity-title').text_content()
    await new_opportunity.click()

    # Step 3: Verify subscription match triggered notification
    # Check notification center
    await page.click('button:has-text("Notifications")')
    notification_panel = page.locator('.notification-panel')
    await expect(notification_panel).to_be_visible()

    # Verify notification for matched opportunity
    notification = notification_panel.locator(f'.notification-item:has-text("{opportunity_title}")')
    await expect(notification).to_be_visible()
    await expect(notification.locator('.match-type')).to_contain_text("Subscription Match")

    # Step 4: Convert opportunity to tender
    await page.goto(f"http://localhost:5173/opportunities/{opportunity_title}")
    await page.click('button:has-text("Convert to Tender")')

    # Fill conversion form
    await page.fill('input[name="estimated_budget"]', "500000")
    await page.click('select[name="assigned_manager"]')
    await page.click('option:has-text("Zhang Wei")')
    await page.click('button[type="submit"]:has-text("Confirm Conversion")')

    # Wait for conversion success
    await expect(page.locator('.ant-message-success')).to_contain_text("converted successfully")

    # Verify redirected to tender page
    await expect(page).to_have_url(re.compile(r"/tenders/\d+"))

    # Step 5: Initiate RPA submission
    await page.click('button:has-text("Submit via RPA")')
    await page.select_option('select[name="platform"]', "shanghai_zfcg_sandbox")
    await page.click('button[type="submit"]:has-text("Start Submission")')

    # Wait for RPA completion
    await expect(page.locator('.rpa-status')).to_contain_text("Completed", timeout=60000)

    # Verify receipt captured
    await expect(page.locator('.submission-receipt')).to_be_visible()

    # Step 6: Verify analytics updated
    await page.goto("http://localhost:5173/analytics/platform-health")

    # Platform metrics should show submission
    platform_card = page.locator('.platform-card:has-text("Shanghai ZFCG")')
    await expect(platform_card).to_be_visible()

    # Submission count should be > 0
    submission_count = platform_card.locator('.submission-count-value')
    await expect(submission_count).to_be_visible()
    count = await submission_count.text_content()
    assert int(count) > 0

    # Verify in subscription analytics
    await page.goto("http://localhost:5173/analytics/subscriptions")

    # Match rate should be updated
    await expect(page.locator('.overall-match-rate')).to_be_visible()
    match_rate = page.locator('.match-rate-value')
    match_rate_text = await match_rate.text_content()
    assert "%" in match_rate_text  # Should display as percentage


@pytest.mark.asyncio
async def test_multi_platform_aggregation_integration(page: Page):
    """Test multi-platform aggregation with deduplication and matching.

    Journey:
    1. Trigger aggregation across multiple platforms
    2. Verify deduplication logic (same tender from multiple platforms)
    3. Verify subscription matching across platforms
    4. Check platform health metrics updated correctly

    Coverage: Cross-platform integration, deduplication, matching algorithms
    """
    # Step 1: Navigate to admin aggregation panel
    await page.goto("http://localhost:5173/admin/platform-aggregation")

    # Trigger aggregation for multiple platforms
    await page.click('button:has-text("Trigger Batch Aggregation")')

    # Select multiple platforms
    await page.check('input[value="shanghai_zfcg"]')
    await page.check('input[value="beijing_ggzy"]')
    await page.check('input[value="guangdong_zfcg"]')

    # Start batch aggregation
    await page.click('button[type="submit"]:has-text("Run Batch Aggregation")')

    # Wait for all platforms to complete
    await expect(page.locator('.batch-progress')).to_contain_text("3/3 completed", timeout=60000)

    # Step 2: Navigate to opportunities dashboard
    await page.goto("http://localhost:5173/opportunities")

    # Apply filter to show duplicates
    await page.click('button:has-text("Filters")')
    await page.check('input[name="show_duplicates"]')

    # Verify duplicate opportunities visible
    duplicate_groups = page.locator('.duplicate-group')
    duplicate_count = await duplicate_groups.count()

    if duplicate_count > 0:
        # Click on first duplicate group
        first_group = duplicate_groups.first
        await first_group.click()

        # Verify shows multiple source platforms
        platforms_list = page.locator('.duplicate-platforms')
        await expect(platforms_list).to_be_visible()

        # Should have entries from different platforms
        platform_items = page.locator('.platform-source-item')
        platform_count = await platform_items.count()
        assert platform_count >= 2  # Same tender from at least 2 platforms

        # Verify deduplication metadata
        await expect(page.locator('.deduplication-confidence')).to_be_visible()
        confidence = page.locator('.confidence-score')
        confidence_text = await confidence.text_content()
        assert "%" in confidence_text  # Confidence score displayed

    # Step 3: Verify subscription matching
    await page.goto("http://localhost:5173/subscriptions")

    # Click on a subscription
    subscription_card = page.locator('.subscription-card').first
    await subscription_card.click()

    # View matched opportunities
    await page.click('button:has-text("View Matches")')

    # Matches panel appears
    matches_panel = page.locator('.matches-panel')
    await expect(matches_panel).to_be_visible()

    # Verify matches from multiple platforms
    match_items = page.locator('.match-item')
    match_count = await match_items.count()
    assert match_count > 0  # Should have at least some matches

    # Check platform diversity
    platform_badges = page.locator('.match-item .platform-badge')
    platform_names = set()
    for i in range(await platform_badges.count()):
        platform_name = await platform_badges.nth(i).text_content()
        platform_names.add(platform_name)

    # Should have matches from multiple platforms
    assert len(platform_names) > 1

    # Step 4: Verify platform health metrics
    await page.goto("http://localhost:5173/analytics/platform-health")

    # All aggregated platforms should show metrics
    for platform in ["Shanghai ZFCG", "Beijing GGZY", "Guangdong ZFCG"]:
        platform_card = page.locator(f'.platform-card:has-text("{platform}")')
        await expect(platform_card).to_be_visible()

        # Verify success rate displayed
        success_rate = platform_card.locator('.success-rate-value')
        await expect(success_rate).to_be_visible()

        # Verify opportunity count updated
        opp_count = platform_card.locator('.opportunity-count-value')
        await expect(opp_count).to_be_visible()
        count = await opp_count.text_content()
        assert int(count) >= 0  # Count should be valid number


@pytest.mark.asyncio
async def test_notification_to_action_workflow(page: Page):
    """Test notification-driven action workflow integration.

    Journey:
    1. User receives notification (subscription match)
    2. User clicks notification to view opportunity
    3. User takes action (convert to tender)
    4. User receives confirmation notification
    5. System tracks user engagement metrics

    Coverage: Notification delivery, user interaction tracking, analytics integration
    """
    # Step 1: Navigate to notification center
    await page.goto("http://localhost:5173/notifications")

    # Verify notifications loaded
    await expect(page.locator('.notification-center')).to_be_visible()

    # Filter by unread notifications
    await page.click('button:has-text("Unread Only")')

    # Verify unread notifications visible
    unread_notifications = page.locator('.notification-item.unread')
    unread_count = await unread_notifications.count()
    assert unread_count > 0  # Should have at least one unread notification

    # Step 2: Click on first subscription match notification
    match_notification = page.locator('.notification-item:has-text("Subscription Match")').first
    await expect(match_notification).to_be_visible()

    # Extract opportunity title from notification
    opportunity_title = await match_notification.locator('.notification-title').text_content()

    # Click notification
    await match_notification.click()

    # Should navigate to opportunity detail
    await expect(page).to_have_url(re.compile(r"/opportunities/"))

    # Verify opportunity title matches notification
    page_title = page.locator('.opportunity-title')
    await expect(page_title).to_contain_text(opportunity_title)

    # Verify notification marked as read
    await page.goto("http://localhost:5173/notifications")
    previously_clicked = page.locator(f'.notification-item:has-text("{opportunity_title}")')
    await expect(previously_clicked).not_to_have_class(re.compile(r"unread"))

    # Step 3: Navigate back to opportunity and take action
    await page.goto(f"http://localhost:5173/opportunities/{opportunity_title}")

    # Convert opportunity to tender
    await page.click('button:has-text("Convert to Tender")')
    await page.fill('input[name="estimated_budget"]', "600000")
    await page.click('select[name="assigned_manager"]')
    await page.click('option:has-text("Zhang Wei")')
    await page.click('button[type="submit"]:has-text("Confirm Conversion")')

    # Wait for conversion success
    await expect(page.locator('.ant-message-success')).to_contain_text("converted successfully")

    # Step 4: Verify confirmation notification received
    await page.goto("http://localhost:5173/notifications")

    # New notification for conversion success
    conversion_notification = page.locator('.notification-item:has-text("Conversion Complete")').first
    await expect(conversion_notification).to_be_visible(timeout=10000)

    # Verify notification details
    await expect(conversion_notification.locator('.notification-title')).to_contain_text(opportunity_title)
    await expect(conversion_notification.locator('.notification-type')).to_contain_text("Conversion")

    # Step 5: Verify user engagement metrics
    await page.goto("http://localhost:5173/analytics/user-engagement")

    # User engagement dashboard
    await expect(page.locator('.engagement-metrics')).to_be_visible()

    # Notification click-through rate
    ctr_metric = page.locator('.metric-notification-ctr')
    await expect(ctr_metric).to_be_visible()

    # Conversion rate from notification
    conversion_rate = page.locator('.metric-notification-conversion')
    await expect(conversion_rate).to_be_visible()

    # Verify action timeline
    timeline = page.locator('.user-action-timeline')
    await expect(timeline).to_be_visible()

    # Timeline should show notification → view → conversion sequence
    timeline_items = page.locator('.timeline-item')
    timeline_count = await timeline_items.count()
    assert timeline_count >= 3  # At least 3 actions: notification, view, conversion

    # Verify timeline events in order
    first_event = timeline_items.nth(0)
    await expect(first_event.locator('.event-type')).to_contain_text("Notification Sent")

    second_event = timeline_items.nth(1)
    await expect(second_event.locator('.event-type')).to_contain_text("Opportunity Viewed")

    third_event = timeline_items.nth(2)
    await expect(third_event.locator('.event-type')).to_contain_text("Conversion Completed")
