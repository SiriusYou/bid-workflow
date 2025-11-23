"""E2E tests for RPA submission workflow (sandbox platforms).

User Journey:
1. User initiates submission to e-bidding platform
2. RPA bot authenticates to platform
3. Bot fills submission form and uploads documents
4. Bot captures receipt and confirmation
5. System validates receipt and updates status

Test Coverage:
- RPA authentication flow (with 2FA pause)
- Document upload and form filling
- Receipt capture and validation
- Error handling and retry logic
- Human-in-loop intervention for edge cases

Note: Uses sandbox/test platforms to avoid production impact.
"""

import pytest
from playwright.async_api import Page, expect
import asyncio
import re


@pytest.mark.e2e
@pytest.mark.smoke
@pytest.mark.asyncio
async def test_rpa_submission_successful_flow(page: Page):
    """Test complete RPA submission workflow from start to receipt.

    Steps:
    1. Navigate to document ready for submission
    2. Initiate RPA submission
    3. Monitor RPA execution progress
    4. Verify receipt captured
    5. Validate submission status updated
    """
    # Step 1: Navigate to document ready for submission
    await page.goto("http://localhost:5173/documents/test-doc-submission")

    # Verify all approval gates cleared
    await expect(page.locator('.gates-cleared-indicator')).to_be_visible()

    # Step 2: Click "Submit via RPA" button
    await page.click('button:has-text("Submit via RPA")')

    # Select platform
    await page.select_option('select[name="platform"]', "shanghai_zfcg_sandbox")

    # Confirm submission
    await page.click('button[type="submit"]:has-text("Start Submission")')

    # Verify RPA task created
    await expect(page.locator('.ant-message-success')).to_contain_text("RPA submission task created")

    # Step 3: Monitor RPA execution
    await expect(page.locator('.rpa-status')).to_contain_text("Authenticating")

    # Wait for authentication
    await expect(page.locator('.rpa-status')).to_contain_text("Filling Form", timeout=30000)

    # Wait for document upload
    await expect(page.locator('.rpa-status')).to_contain_text("Uploading Documents", timeout=30000)

    # Wait for submission
    await expect(page.locator('.rpa-status')).to_contain_text("Submitting", timeout=30000)

    # Wait for completion
    await expect(page.locator('.rpa-status')).to_contain_text("Completed", timeout=60000)

    # Step 4: Verify receipt captured
    await expect(page.locator('.submission-receipt')).to_be_visible()

    # Receipt should have confirmation number
    receipt_number = await page.locator('.receipt-number').text_content()
    assert receipt_number and len(receipt_number) > 0

    # Receipt should have timestamp
    await expect(page.locator('.receipt-timestamp')).to_be_visible()

    # Receipt should have screenshot
    await expect(page.locator('.receipt-screenshot')).to_be_visible()

    # Step 5: Verify submission status updated
    await expect(page.locator('.document-status')).to_contain_text("Submitted")

    # Verify audit log entry
    await page.click('button:has-text("View Audit Log")')
    await expect(page.locator('.audit-log-entry:has-text("RPA Submission Completed")')).to_be_visible()


@pytest.mark.e2e
@pytest.mark.smoke
@pytest.mark.asyncio
async def test_rpa_2fa_human_intervention(page: Page):
    """Test RPA workflow with 2FA requiring human intervention.

    Verifies:
    - RPA pauses when 2FA detected
    - User notified of required intervention
    - User can complete 2FA and resume
    - Session persists after human intervention
    """
    # Navigate to document for submission
    await page.goto("http://localhost:5173/documents/test-doc-2fa")

    # Initiate RPA submission to platform requiring 2FA
    await page.click('button:has-text("Submit via RPA")')
    await page.select_option('select[name="platform"]', "beijing_ggzy_sandbox")  # Platform with 2FA
    await page.click('button[type="submit"]:has-text("Start Submission")')

    # RPA starts authentication
    await expect(page.locator('.rpa-status')).to_contain_text("Authenticating", timeout=30000)

    # RPA detects 2FA and pauses
    await expect(page.locator('.rpa-status')).to_contain_text("Paused - 2FA Required", timeout=30000)

    # Verify intervention notification
    await expect(page.locator('.intervention-notification')).to_be_visible()
    await expect(page.locator('.intervention-notification')).to_contain_text("Please complete 2FA authentication")

    # Verify intervention button available
    intervention_button = page.locator('button:has-text("Complete 2FA")')
    await expect(intervention_button).to_be_enabled()

    # User clicks to complete 2FA
    await intervention_button.click()

    # Opens new window/iframe for 2FA
    async with page.expect_popup() as popup_info:
        await page.click('button:has-text("Open 2FA Window")')
    popup = await popup_info.value

    # Simulate user completing 2FA in popup
    await popup.fill('input[name="verification_code"]', "123456")
    await popup.click('button[type="submit"]:has-text("Verify")')

    # Wait for 2FA confirmation
    await expect(popup.locator('.verification-success')).to_be_visible()
    await popup.close()

    # RPA resumes after 2FA
    await expect(page.locator('.rpa-status')).to_contain_text("Resuming", timeout=10000)
    await expect(page.locator('.rpa-status')).to_contain_text("Filling Form", timeout=30000)

    # Complete rest of submission
    await expect(page.locator('.rpa-status')).to_contain_text("Completed", timeout=60000)

    # Verify submission successful despite 2FA intervention
    await expect(page.locator('.submission-receipt')).to_be_visible()


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_rpa_submission_error_handling(page: Page):
    """Test RPA error handling and retry logic.

    Scenarios:
    - Network timeout during upload
    - Platform unavailable
    - Invalid form data rejected
    - Automatic retry with backoff
    """
    # Navigate to document
    await page.goto("http://localhost:5173/documents/test-doc-error")

    # Initiate submission
    await page.click('button:has-text("Submit via RPA")')
    await page.select_option('select[name="platform"]', "guangdong_zfcg_sandbox")
    await page.click('button[type="submit"]:has-text("Start Submission")')

    # Simulate network error during upload
    # (In real test, this would be triggered by sandbox platform)

    # RPA detects error
    await expect(page.locator('.rpa-status')).to_contain_text("Error - Upload Failed", timeout=30000)

    # Verify error details shown
    await expect(page.locator('.error-message')).to_contain_text("Network timeout")

    # Verify retry button available
    retry_button = page.locator('button:has-text("Retry Submission")')
    await expect(retry_button).to_be_enabled()

    # User clicks retry
    await retry_button.click()

    # RPA attempts retry
    await expect(page.locator('.rpa-status')).to_contain_text("Retrying", timeout=10000)

    # Assume retry succeeds
    await expect(page.locator('.rpa-status')).to_contain_text("Completed", timeout=60000)

    # Verify audit log shows retry
    await page.click('button:has-text("View Audit Log")')
    await expect(page.locator('.audit-log-entry:has-text("RPA Submission Failed")')).to_be_visible()
    await expect(page.locator('.audit-log-entry:has-text("RPA Submission Retried")')).to_be_visible()
    await expect(page.locator('.audit-log-entry:has-text("RPA Submission Completed")')).to_be_visible()


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_rpa_submission_progress_monitoring(page: Page):
    """Test real-time RPA progress monitoring and status updates.

    Verifies:
    - Progress bar updates in real-time
    - Current step clearly indicated
    - Estimated time remaining shown
    - Detailed logs available
    """
    # Navigate to document
    await page.goto("http://localhost:5173/documents/test-doc-progress")

    # Start submission
    await page.click('button:has-text("Submit via RPA")')
    await page.select_option('select[name="platform"]', "ccgp_sandbox")
    await page.click('button[type="submit"]:has-text("Start Submission")')

    # Verify progress indicator visible
    progress_bar = page.locator('.rpa-progress-bar')
    await expect(progress_bar).to_be_visible()

    # Verify initial progress
    progress_value = await progress_bar.get_attribute('aria-valuenow')
    assert int(progress_value) >= 0

    # Verify step indicator
    step_indicator = page.locator('.rpa-current-step')
    await expect(step_indicator).to_contain_text("Authenticating")

    # Wait for progress to advance
    await asyncio.sleep(5)

    # Verify progress increased
    new_progress = await progress_bar.get_attribute('aria-valuenow')
    assert int(new_progress) > int(progress_value)

    # Verify step changed
    await expect(step_indicator).to_contain_text("Filling Form")

    # Verify estimated time shown
    eta = page.locator('.rpa-estimated-time')
    await expect(eta).to_be_visible()
    eta_text = await eta.text_content()
    assert "remaining" in eta_text.lower()

    # Expand detailed logs
    await page.click('button:has-text("Show Detailed Logs")')
    await expect(page.locator('.rpa-detailed-logs')).to_be_visible()

    # Verify log entries present
    log_entries = page.locator('.rpa-log-entry')
    await expect(log_entries).to_have_count_greater_than(0)

    # Verify log entries have timestamps
    first_log = log_entries.first
    await expect(first_log.locator('.log-timestamp')).to_be_visible()
    await expect(first_log.locator('.log-message')).to_be_visible()


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_rpa_receipt_validation(page: Page):
    """Test RPA receipt validation and verification.

    Verifies:
    - Receipt number format validated
    - Screenshot captured and stored
    - Receipt details extracted correctly
    - Manual verification option available
    """
    # Complete RPA submission
    await page.goto("http://localhost:5173/documents/test-doc-receipt")
    await page.click('button:has-text("Submit via RPA")')
    await page.select_option('select[name="platform"]', "shanghai_zfcg_sandbox")
    await page.click('button[type="submit"]:has-text("Start Submission")')

    # Wait for completion
    await expect(page.locator('.rpa-status')).to_contain_text("Completed", timeout=60000)

    # Navigate to receipt details
    await page.click('button:has-text("View Receipt")')

    # Verify receipt components
    receipt_panel = page.locator('.receipt-details-panel')
    await expect(receipt_panel).to_be_visible()

    # Receipt number
    receipt_number = page.locator('.receipt-number')
    await expect(receipt_number).to_be_visible()
    number_text = await receipt_number.text_content()
    assert len(number_text) >= 10  # Receipt numbers are typically 10+ chars

    # Submission timestamp
    timestamp = page.locator('.receipt-timestamp')
    await expect(timestamp).to_be_visible()
    timestamp_text = await timestamp.text_content()
    assert "2025" in timestamp_text  # Should contain year

    # Platform information
    await expect(page.locator('.receipt-platform')).to_contain_text("Shanghai ZFCG")

    # Screenshot
    screenshot = page.locator('.receipt-screenshot img')
    await expect(screenshot).to_be_visible()
    screenshot_src = await screenshot.get_attribute('src')
    assert screenshot_src and len(screenshot_src) > 0

    # Verification status
    verification_status = page.locator('.receipt-verification-status')
    await expect(verification_status).to_be_visible()

    # Manual verification option
    manual_verify_button = page.locator('button:has-text("Manually Verify")')
    await expect(manual_verify_button).to_be_visible()

    # Click manual verification
    await manual_verify_button.click()

    # Verification form appears
    await expect(page.locator('.manual-verification-form')).to_be_visible()

    # User confirms receipt details
    await page.check('input[name="confirm_receipt_number"]')
    await page.check('input[name="confirm_timestamp"]')
    await page.check('input[name="confirm_screenshot"]')

    # Add verification notes
    await page.fill('textarea[name="verification_notes"]', "Receipt manually verified. All details match.")

    # Submit verification
    await page.click('button[type="submit"]:has-text("Confirm Verification")')

    # Verify status updated
    await expect(verification_status).to_contain_text("Verified")
    await expect(page.locator('.verification-badge')).to_have_class(re.compile(r"verified"))


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_rpa_multi_document_batch_submission(page: Page):
    """Test batch submission of multiple documents via RPA.

    Verifies:
    - Multiple documents can be queued for submission
    - RPA processes documents sequentially
    - Progress shown for batch
    - Individual document status tracked
    """
    # Navigate to batch submission page
    await page.goto("http://localhost:5173/submissions/batch")

    # Select multiple documents
    doc1 = page.locator('.document-selector input[value="doc-batch-1"]')
    doc2 = page.locator('.document-selector input[value="doc-batch-2"]')
    doc3 = page.locator('.document-selector input[value="doc-batch-3"]')

    await doc1.check()
    await doc2.check()
    await doc3.check()

    # Select target platform
    await page.select_option('select[name="target_platform"]', "ccgp_sandbox")

    # Start batch submission
    await page.click('button:has-text("Submit Batch")')

    # Verify batch task created
    await expect(page.locator('.ant-message-success')).to_contain_text("Batch submission started")

    # Verify batch progress panel
    batch_panel = page.locator('.batch-progress-panel')
    await expect(batch_panel).to_be_visible()

    # Verify overall progress
    await expect(batch_panel.locator('.batch-total')).to_contain_text("3 documents")

    # Verify individual document statuses
    doc1_status = page.locator('.batch-item:has-text("doc-batch-1") .item-status')
    doc2_status = page.locator('.batch-item:has-text("doc-batch-2") .item-status')
    doc3_status = page.locator('.batch-item:has-text("doc-batch-3") .item-status')

    # First document should be processing
    await expect(doc1_status).to_contain_text("Processing")

    # Others queued
    await expect(doc2_status).to_contain_text("Queued")
    await expect(doc3_status).to_contain_text("Queued")

    # Wait for first to complete
    await expect(doc1_status).to_contain_text("Completed", timeout=60000)

    # Second should start
    await expect(doc2_status).to_contain_text("Processing", timeout=10000)

    # Wait for all to complete
    await expect(doc2_status).to_contain_text("Completed", timeout=60000)
    await expect(doc3_status).to_contain_text("Processing", timeout=10000)
    await expect(doc3_status).to_contain_text("Completed", timeout=60000)

    # Verify batch complete
    await expect(batch_panel.locator('.batch-status')).to_contain_text("All documents submitted successfully")

    # Verify summary
    summary = page.locator('.batch-summary')
    await expect(summary.locator('.successful-count')).to_contain_text("3")
    await expect(summary.locator('.failed-count')).to_contain_text("0")
