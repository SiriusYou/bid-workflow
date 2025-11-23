"""E2E tests for opportunity to tender conversion workflow.

User Journey:
1. User views opportunity details
2. Clicks "Convert to Tender" button
3. Fills conversion form (budget estimate, manager assignment, priority)
4. Confirms conversion
5. System creates tender and executes post-conversion triggers
6. User verifies tender created with calendar entries and team assignment

Test Coverage:
- FR-006: Opportunity → Tender conversion workflow
- FR-007: Post-conversion triggers (calendar, team assignment, checklist)
- Conversion validation (required fields, budget constraints)
- Rollback functionality for failed conversions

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
async def test_manual_conversion_workflow(page: Page):
    """Test user converts opportunity to tender manually.

    Journey:
    1. Navigate to opportunity detail page
    2. Click "Convert to Tender" button
    3. Fill conversion form (budget estimate, manager assignment)
    4. Submit conversion
    5. Verify tender created with correct attributes
    6. Verify post-conversion triggers executed (calendar, team, checklist)

    Coverage: FR-006 (Opportunity → Tender conversion), FR-007 (Post-conversion triggers)
    """
    # Step 1: Navigate to opportunity detail page
    await page.goto("http://localhost:5173/opportunities/test-opp-001")
    await expect(page.locator('.opportunity-detail-header')).to_be_visible()

    # Verify opportunity title and basic info
    await expect(page.locator('.opportunity-title')).to_contain_text("Test Software Procurement")
    await expect(page.locator('.opportunity-budget')).to_contain_text("¥500,000")

    # Step 2: Click "Convert to Tender" button
    await page.click('button:has-text("Convert to Tender")')

    # Conversion modal appears
    await expect(page.locator('.conversion-modal')).to_be_visible()
    await expect(page.locator('.modal-title')).to_contain_text("Convert to Tender")

    # Step 3: Fill conversion form
    # Budget estimate (required)
    await page.fill('input[name="estimated_budget"]', "480000")

    # Assign bid manager (required)
    await page.click('select[name="assigned_manager"]')
    await page.click('option:has-text("Zhang Wei (Bid Manager)")')

    # Set priority
    await page.select_option('select[name="priority"]', "high")

    # Add conversion notes
    await page.fill('textarea[name="conversion_notes"]', "High-priority project, competitive bidding expected")

    # Step 4: Submit conversion
    await page.click('button[type="submit"]:has-text("Confirm Conversion")')

    # Verify success notification
    await expect(page.locator('.ant-message-success')).to_contain_text("Opportunity converted to tender successfully")

    # Step 5: Verify navigation to tender detail page
    await expect(page).to_have_url(re.compile(r"/tenders/\d+"))

    # Verify tender attributes match conversion input
    await expect(page.locator('.tender-title')).to_contain_text("Test Software Procurement")
    await expect(page.locator('.tender-budget')).to_contain_text("¥480,000")
    await expect(page.locator('.tender-priority-badge')).to_contain_text("High")
    await expect(page.locator('.assigned-manager')).to_contain_text("Zhang Wei")

    # Step 6: Verify post-conversion triggers executed
    # Calendar entries created
    await page.click('button:has-text("View Calendar")')
    await expect(page.locator('.calendar-entry:has-text("Clarification Deadline")')).to_be_visible()
    await expect(page.locator('.calendar-entry:has-text("Bid Opening")')).to_be_visible()

    # Default team assigned
    await page.click('button:has-text("Team Members")')
    await expect(page.locator('.team-member-list')).to_contain_text("Zhang Wei")

    # Initial checklist created
    await page.click('button:has-text("Checklist")')
    await expect(page.locator('.checklist-item')).to_have_count(5)  # Standard initial checklist


@pytest.mark.asyncio
async def test_conversion_with_validation_errors(page: Page):
    """Test conversion form validation and error handling.

    Verifies:
    - Required fields validation (budget, manager)
    - Budget constraints (cannot exceed opportunity budget by >20%)
    - Descriptive error messages
    - Form state preservation on validation failure

    Coverage: FR-006 (Conversion validation rules)
    """
    # Navigate to opportunity
    await page.goto("http://localhost:5173/opportunities/test-opp-002")
    await page.click('button:has-text("Convert to Tender")')

    # Step 1: Try to submit without required fields
    await page.click('button[type="submit"]:has-text("Confirm Conversion")')

    # Verify validation errors displayed
    await expect(page.locator('.field-error:has-text("Budget estimate is required")')).to_be_visible()
    await expect(page.locator('.field-error:has-text("Bid manager is required")')).to_be_visible()

    # Step 2: Enter budget exceeding opportunity budget by >20%
    # Opportunity budget: ¥500,000, max allowed: ¥600,000 (120%)
    await page.fill('input[name="estimated_budget"]', "650000")  # 130% - should fail
    await page.click('select[name="assigned_manager"]')
    await page.click('option:has-text("Zhang Wei")')

    await page.click('button[type="submit"]:has-text("Confirm Conversion")')

    # Verify budget constraint error
    await expect(page.locator('.field-error')).to_contain_text("Budget estimate cannot exceed opportunity budget by more than 20%")

    # Step 3: Correct the budget and verify successful conversion
    await page.fill('input[name="estimated_budget"]', "550000")  # 110% - should succeed
    await page.click('button[type="submit"]:has-text("Confirm Conversion")')

    # Success
    await expect(page.locator('.ant-message-success')).to_contain_text("converted successfully")


@pytest.mark.asyncio
async def test_conversion_rollback_on_trigger_failure(page: Page):
    """Test conversion rollback when post-conversion triggers fail.

    Journey:
    1. Initiate conversion with valid data
    2. Simulate calendar creation failure
    3. Verify tender NOT created (rollback)
    4. Verify user notified of failure
    5. Verify opportunity remains unconverted

    Coverage: FR-007 (Post-conversion trigger error handling and rollback)
    """
    # Navigate to opportunity
    await page.goto("http://localhost:5173/opportunities/test-opp-rollback")

    # Mark this opportunity to trigger calendar failure (test fixture)
    await page.click('button:has-text("Convert to Tender")')
    await page.fill('input[name="estimated_budget"]', "500000")
    await page.click('select[name="assigned_manager"]')
    await page.click('option:has-text("Zhang Wei")')

    # Submit conversion
    await page.click('button[type="submit"]:has-text("Confirm Conversion")')

    # Verify error notification (calendar service unavailable)
    await expect(page.locator('.ant-message-error')).to_contain_text("Conversion failed: Unable to create calendar entries")

    # Verify user remains on opportunity page (no navigation to tender)
    await expect(page).to_have_url(re.compile(r"/opportunities/test-opp-rollback"))

    # Verify opportunity still shows "Not Converted" status
    await expect(page.locator('.conversion-status')).to_contain_text("Not Converted")

    # Verify "Convert to Tender" button still available
    await expect(page.locator('button:has-text("Convert to Tender")')).to_be_enabled()


@pytest.mark.asyncio
async def test_batch_conversion_workflow(page: Page):
    """Test batch conversion of multiple opportunities.

    Journey:
    1. Navigate to opportunities list
    2. Select multiple opportunities for batch conversion
    3. Fill batch conversion form (common manager, priority)
    4. Confirm batch conversion
    5. Verify all opportunities converted to tenders
    6. Verify batch conversion audit log

    Coverage: FR-006 (Batch conversion operations)
    """
    # Navigate to opportunities dashboard
    await page.goto("http://localhost:5173/opportunities")

    # Step 1: Select multiple opportunities
    await page.check('.opportunity-checkbox[data-id="opp-001"]')
    await page.check('.opportunity-checkbox[data-id="opp-002"]')
    await page.check('.opportunity-checkbox[data-id="opp-003"]')

    # Verify batch action toolbar appears
    await expect(page.locator('.batch-action-toolbar')).to_be_visible()
    await expect(page.locator('.selected-count')).to_contain_text("3 selected")

    # Step 2: Click batch convert button
    await page.click('button:has-text("Batch Convert to Tenders")')

    # Batch conversion modal
    await expect(page.locator('.batch-conversion-modal')).to_be_visible()

    # Step 3: Fill common parameters
    await page.click('select[name="assigned_manager"]')
    await page.click('option:has-text("Zhang Wei")')
    await page.select_option('select[name="priority"]', "medium")

    # Confirm
    await page.click('button[type="submit"]:has-text("Convert All")')

    # Step 4: Verify batch conversion progress
    await expect(page.locator('.conversion-progress')).to_be_visible()

    # Wait for completion
    await page.wait_for_selector('.conversion-complete', timeout=10000)

    # Verify success summary
    await expect(page.locator('.conversion-summary')).to_contain_text("3 opportunities converted successfully")

    # Step 5: Verify audit log entry
    await page.click('button:has-text("View Audit Log")')
    await expect(page.locator('.audit-log-entry:has-text("Batch Conversion")')).to_be_visible()
    await expect(page.locator('.audit-log-entry .details')).to_contain_text("3 opportunities")
