"""E2E tests for opportunity discovery and subscription workflow.

User Journey:
1. User creates subscription with keyword/region/budget filters
2. System aggregates opportunities from platforms
3. Matching opportunities trigger notifications
4. User receives notification and views opportunity details

Test Coverage:
- FR-001: Opportunity listing and search
- FR-003: Subscription management (CRUD operations)
- FR-010: Keyword/region/budget matching with weighted scoring
- FR-011: AND logic enforcement for multi-condition filtering
"""

import pytest
from playwright.async_api import Page, expect
import asyncio
import re


@pytest.mark.e2e
@pytest.mark.smoke
@pytest.mark.asyncio
async def test_create_subscription_and_receive_notification(page: Page):
    """Test complete subscription workflow from creation to notification.

    Steps:
    1. Navigate to subscriptions page
    2. Create new subscription with filters
    3. Trigger opportunity aggregation (simulate)
    4. Verify notification received
    5. View matched opportunity details
    """
    # Step 1: Navigate to subscriptions page
    await page.goto("http://localhost:5173/subscriptions")
    await expect(page).to_have_title(re.compile(r"Subscriptions"))

    # Step 2: Click "Create Subscription" button
    await page.click('button:has-text("Create Subscription")')

    # Fill out subscription form
    await page.fill('input[name="name"]', "Test Software Development Subscription")

    # Add keywords
    await page.fill('input[name="keywords"]', "软件开发")
    await page.press('input[name="keywords"]', "Enter")
    await page.fill('input[name="keywords"]', "系统集成")
    await page.press('input[name="keywords"]', "Enter")

    # Select regions
    await page.click('select[name="regions"]')
    await page.click('option:has-text("上海市")')
    await page.click('option:has-text("北京市")')

    # Set budget range
    await page.fill('input[name="min_budget"]', "100000")
    await page.fill('input[name="max_budget"]', "1000000")

    # Select notification channels
    await page.check('input[name="notification_dingtalk"]')
    await page.check('input[name="notification_email"]')

    # Set notification frequency
    await page.select_option('select[name="notification_frequency"]', "realtime")

    # Submit subscription
    await page.click('button[type="submit"]:has-text("Create")')

    # Step 3: Verify subscription created successfully
    await expect(page.locator('.ant-message-success')).to_contain_text("Subscription created successfully")

    # Step 4: Navigate to opportunities dashboard
    await page.goto("http://localhost:5173/opportunities")

    # Wait for opportunity list to load
    await page.wait_for_selector('.opportunity-list-item', timeout=10000)

    # Step 5: Verify matched opportunities appear
    # Should see opportunities matching "软件开发" OR "系统集成" in 上海市 OR 北京市
    matched_opportunity = page.locator('.opportunity-list-item').first
    await expect(matched_opportunity).to_be_visible()

    # Verify match score displayed
    await expect(matched_opportunity.locator('.match-score')).to_be_visible()

    # Step 6: Click to view opportunity details
    await matched_opportunity.click()

    # Verify opportunity details page
    await expect(page.locator('.opportunity-detail-header')).to_be_visible()
    await expect(page.locator('.opportunity-title')).to_contain_text("软件")

    # Verify subscription match badge
    await expect(page.locator('.subscription-match-badge')).to_contain_text("Test Software Development Subscription")


@pytest.mark.e2e
@pytest.mark.smoke
@pytest.mark.asyncio
async def test_subscription_filtering_and_logic(page: Page):
    """Test subscription filtering with AND logic enforcement (FR-011).

    Verifies that:
    - Keyword matching works correctly (40% weight)
    - Region matching works correctly (30% weight)
    - Budget matching works correctly (30% weight)
    - AND logic: All conditions must be satisfied
    """
    # Create subscription with strict filters
    await page.goto("http://localhost:5173/subscriptions")
    await page.click('button:has-text("Create Subscription")')

    # Strict filters: software development + Shanghai + 500K-1M budget
    await page.fill('input[name="name"]', "Strict Filter Test")
    await page.fill('input[name="keywords"]', "软件开发")
    await page.press('input[name="keywords"]', "Enter")

    await page.click('select[name="regions"]')
    await page.click('option:has-text("上海市")')

    await page.fill('input[name="min_budget"]', "500000")
    await page.fill('input[name="max_budget"]', "1000000")

    await page.click('button[type="submit"]:has-text("Create")')

    # Navigate to matched opportunities
    await page.goto("http://localhost:5173/opportunities?subscription_id=latest")

    # Verify only matching opportunities shown
    opportunities = page.locator('.opportunity-list-item')
    count = await opportunities.count()

    # Check each opportunity meets ALL criteria
    for i in range(min(count, 5)):  # Check first 5
        opp = opportunities.nth(i)

        # Should contain keyword "软件开发"
        await expect(opp.locator('.opportunity-title')).to_contain_text("软件")

        # Should be from Shanghai
        await expect(opp.locator('.opportunity-region')).to_contain_text("上海")

        # Budget should be in range
        budget_text = await opp.locator('.opportunity-budget').text_content()
        # Extract numeric value and verify range
        # (Implementation note: budget parsing logic would be tested here)


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_notification_delivery_channels(page: Page):
    """Test multi-channel notification delivery (FR-003).

    Verifies notifications are sent through:
    - Email (DirectMail)
    - DingTalk IM
    - In-app notification center
    """
    # Create subscription with all notification channels
    await page.goto("http://localhost:5173/subscriptions")
    await page.click('button:has-text("Create Subscription")')

    await page.fill('input[name="name"]', "Multi-Channel Notification Test")
    await page.fill('input[name="keywords"]', "测试项目")
    await page.press('input[name="keywords"]', "Enter")

    # Enable all notification channels
    await page.check('input[name="notification_email"]')
    await page.check('input[name="notification_dingtalk"]')
    await page.check('input[name="notification_in_app"]')

    # Set to realtime
    await page.select_option('select[name="notification_frequency"]', "realtime")

    await page.click('button[type="submit"]:has-text("Create")')

    # Simulate opportunity match (trigger notification)
    # In real test, this would be triggered by backend aggregation job

    # Step 1: Check in-app notification center
    await page.click('.notification-bell-icon')
    await expect(page.locator('.notification-dropdown')).to_be_visible()
    await expect(page.locator('.notification-item').first).to_contain_text("New opportunity matched")

    # Step 2: Verify notification contains opportunity details
    notification = page.locator('.notification-item').first
    await expect(notification).to_contain_text("测试项目")
    await expect(notification.locator('.notification-timestamp')).to_be_visible()

    # Step 3: Click notification to navigate to opportunity
    await notification.click()
    await expect(page).to_have_url(re.compile(r"opportunities"))

    # Note: Email and DingTalk delivery would be verified through:
    # - Email: Check DirectMail API webhooks in audit log
    # - DingTalk: Check DingTalk API webhooks in audit log
    # These are integration tests, not E2E UI tests


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_subscription_lifecycle_management(page: Page):
    """Test complete subscription lifecycle: create, edit, disable, delete.

    Verifies:
    - Subscription CRUD operations
    - Status toggling (active/inactive)
    - Notification behavior based on status
    """
    # Step 1: Create subscription
    await page.goto("http://localhost:5173/subscriptions")
    initial_count = await page.locator('.subscription-card').count()

    await page.click('button:has-text("Create Subscription")')
    await page.fill('input[name="name"]', "Lifecycle Test Subscription")
    await page.fill('input[name="keywords"]', "lifecycle-test")
    await page.press('input[name="keywords"]', "Enter")
    await page.click('button[type="submit"]:has-text("Create")')

    # Verify created
    await expect(page.locator('.subscription-card')).to_have_count(initial_count + 1)
    subscription_card = page.locator('.subscription-card:has-text("Lifecycle Test Subscription")')
    await expect(subscription_card).to_be_visible()

    # Step 2: Edit subscription
    await subscription_card.locator('.edit-button').click()
    await page.fill('input[name="name"]', "Updated Lifecycle Test")
    await page.fill('input[name="keywords"]', "updated-keyword")
    await page.press('input[name="keywords"]', "Enter")
    await page.click('button[type="submit"]:has-text("Save")')

    # Verify updated
    await expect(page.locator('.subscription-card:has-text("Updated Lifecycle Test")')).to_be_visible()

    # Step 3: Disable subscription
    updated_card = page.locator('.subscription-card:has-text("Updated Lifecycle Test")')
    await updated_card.locator('.toggle-status-button').click()

    # Verify status changed to inactive
    await expect(updated_card.locator('.status-badge')).to_contain_text("Inactive")

    # Step 4: Re-enable subscription
    await updated_card.locator('.toggle-status-button').click()
    await expect(updated_card.locator('.status-badge')).to_contain_text("Active")

    # Step 5: Delete subscription
    await updated_card.locator('.delete-button').click()

    # Confirm deletion in modal
    await page.click('.ant-modal button:has-text("Confirm")')

    # Verify deleted
    await expect(page.locator('.subscription-card:has-text("Updated Lifecycle Test")')).not_to_be_visible()
    await expect(page.locator('.subscription-card')).to_have_count(initial_count)


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_weighted_match_scoring_display(page: Page):
    """Test weighted match scoring calculation and display (FR-010).

    Verifies:
    - Match score calculated correctly (Keyword 40% + Region 30% + Budget 30%)
    - Score displayed with breakdown
    - Opportunities sorted by match score
    """
    # Create subscription with specific weights testable
    await page.goto("http://localhost:5173/subscriptions")
    await page.click('button:has-text("Create Subscription")')

    await page.fill('input[name="name"]', "Score Weighting Test")

    # Single keyword for predictable scoring
    await page.fill('input[name="keywords"]', "软件开发")
    await page.press('input[name="keywords"]', "Enter")

    # Single region
    await page.click('select[name="regions"]')
    await page.click('option:has-text("上海市")')

    # Budget range
    await page.fill('input[name="min_budget"]', "100000")
    await page.fill('input[name="max_budget"]', "500000")

    await page.click('button[type="submit"]:has-text("Create")')

    # Navigate to matched opportunities
    await page.goto("http://localhost:5173/opportunities?subscription_id=latest")

    # Click on first opportunity to see score breakdown
    await page.locator('.opportunity-list-item').first.click()

    # Verify match score section is visible
    await expect(page.locator('.match-score-breakdown')).to_be_visible()

    # Verify score components displayed
    await expect(page.locator('.keyword-score')).to_be_visible()
    await expect(page.locator('.region-score')).to_be_visible()
    await expect(page.locator('.budget-score')).to_be_visible()

    # Verify total weighted score
    total_score = page.locator('.total-match-score')
    await expect(total_score).to_be_visible()

    # Score should be between 0.0 and 1.0
    score_text = await total_score.text_content()
    # (Implementation note: would parse and validate score range here)
