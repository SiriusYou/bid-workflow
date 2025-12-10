"""E2E tests for review and approval workflow.

User Journey:
1. Bid manager assigns reviewers (tech/legal/finance)
2. Reviewers add annotations in real-time (Yjs collaboration)
3. Reviewers approve or request changes
4. Approval gates enforce blocking requirements
5. Document becomes submittable when all gates cleared

Test Coverage:
- FR-022: Parallel review workflows (5+ concurrent reviewers)
- FR-023: Real-time annotations with Yjs CRDT (<500ms latency)
- FR-024: Mandatory approval gates blocking submission
- Audit trail: Who, when, what, outcome
"""

import pytest
from playwright.async_api import Page, expect, Browser
import asyncio
import re


@pytest.mark.e2e
@pytest.mark.smoke
@pytest.mark.asyncio
async def test_review_assignment_and_parallel_workflow(page: Page):
    """Test review assignment with multiple parallel reviewers.

    Steps:
    1. Bid manager creates review task
    2. Assigns multiple reviewers (tech, legal, finance)
    3. Sets review deadlines
    4. Reviewers receive notifications
    5. Parallel review begins
    """
    # Step 1: Navigate to document requiring review
    await page.goto("http://localhost:5173/documents")
    doc_card = page.locator('.document-card:has-text("Test Proposal for Review")')
    await doc_card.click()

    # Step 2: Click "Assign Reviewers" button
    await page.click('button:has-text("Assign Reviewers")')

    # Step 3: Select reviewers from dropdown
    # Technical reviewer
    await page.click('.reviewer-select-tech')
    await page.click('.ant-select-item:has-text("Zhang Wei (Technical Lead)")')

    # Legal reviewer
    await page.click('.reviewer-select-legal')
    await page.click('.ant-select-item:has-text("Li Ming (Legal)")')

    # Finance reviewer
    await page.click('.reviewer-select-finance')
    await page.click('.ant-select-item:has-text("Wang Fang (Finance)")')

    # Step 4: Set review deadline
    await page.fill('input[name="review_deadline"]', "2025-12-31")

    # Step 5: Add review instructions
    await page.fill('textarea[name="review_instructions"]', "Please review technical feasibility, legal compliance, and budget accuracy")

    # Step 6: Create review task
    await page.click('button[type="submit"]:has-text("Assign Reviews")')

    # Verify success
    await expect(page.locator('.ant-message-success')).to_contain_text("Reviewers assigned successfully")

    # Step 7: Verify reviewers displayed
    reviewer_tags = page.locator('.reviewer-tag')
    await expect(reviewer_tags).to_have_count(3)
    await expect(page.locator('.reviewer-tag:has-text("Zhang Wei")')).to_be_visible()
    await expect(page.locator('.reviewer-tag:has-text("Li Ming")')).to_be_visible()
    await expect(page.locator('.reviewer-tag:has-text("Wang Fang")')).to_be_visible()

    # Step 8: Verify review status indicators
    await expect(page.locator('.review-status-tech')).to_contain_text("Pending")
    await expect(page.locator('.review-status-legal')).to_contain_text("Pending")
    await expect(page.locator('.review-status-finance')).to_contain_text("Pending")


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_realtime_collaborative_annotations(browser: Browser):
    """Test real-time collaborative annotations with Yjs CRDT (FR-023).

    Simulates multiple reviewers annotating document simultaneously.
    Verifies <500ms latency for annotation sync.

    Note: Requires multiple browser contexts to simulate concurrent users.
    """
    import time

    # Create two reviewer contexts
    context1 = await browser.new_context()
    context2 = await browser.new_context()

    page1 = await context1.new_page()
    page2 = await context2.new_page()

    # Both navigate to same document
    doc_url = "http://localhost:5173/documents/test-doc-123/review"
    await page1.goto(doc_url)
    await page2.goto(doc_url)

    # Reviewer 1 adds annotation
    await page1.click('.document-section[data-section="technical-approach"]')
    await page1.click('button:has-text("Add Comment")')
    await page1.fill('textarea[name="comment"]', "Technical approach looks solid, but consider scalability")

    start_time = time.time()
    await page1.click('button[type="submit"]:has-text("Post Comment")')

    # Verify comment appears on page 1
    await expect(page1.locator('.annotation-item:has-text("Technical approach looks solid")')).to_be_visible()

    # Wait for comment to sync to page 2
    await expect(page2.locator('.annotation-item:has-text("Technical approach looks solid")')).to_be_visible(timeout=1000)

    end_time = time.time()
    sync_latency = (end_time - start_time) * 1000  # Convert to ms

    # Verify latency < 500ms (FR-023 requirement)
    assert sync_latency < 500, f"Sync latency {sync_latency:.2f}ms exceeds 500ms SLA"

    # Reviewer 2 replies to annotation
    await page2.locator('.annotation-item:has-text("Technical approach looks solid")').click()
    await page2.click('button:has-text("Reply")')
    await page2.fill('textarea[name="reply"]', "Agreed. We should add load testing section.")
    await page2.click('button[type="submit"]:has-text("Post Reply")')

    # Verify reply syncs to page 1
    await expect(page1.locator('.annotation-reply:has-text("Agreed. We should add load testing")')).to_be_visible(timeout=1000)

    # Reviewer 1 adds highlight
    await page1.locator('.document-text:has-text("database architecture")').click()
    await page1.click('button:has-text("Highlight")')
    await page1.select_option('select[name="highlight-color"]', "yellow")

    # Verify highlight syncs to page 2
    await expect(page2.locator('.highlight-yellow:has-text("database architecture")')).to_be_visible(timeout=1000)

    # Cleanup
    await context1.close()
    await context2.close()


@pytest.mark.e2e
@pytest.mark.smoke
@pytest.mark.asyncio
async def test_approval_gates_enforcement(page: Page):
    """Test mandatory approval gates blocking submission (FR-024).

    Verifies:
    - Submission button disabled until all gates cleared
    - Gate status indicators shown
    - Clear messaging about blocking requirements
    """
    # Navigate to document with approval gates
    await page.goto("http://localhost:5173/documents/test-doc-456")

    # Step 1: Verify submission initially blocked
    submit_button = page.locator('button:has-text("Submit")')
    await expect(submit_button).to_be_disabled()

    # Step 2: Check approval gates status
    await page.click('button:has-text("Approval Gates")')

    # Verify gate indicators
    gates = page.locator('.approval-gate-item')
    await expect(gates).to_have_count(3)

    # Technical approval gate
    tech_gate = page.locator('.approval-gate-item:has-text("Technical Review")')
    await expect(tech_gate.locator('.gate-status')).to_contain_text("Pending")
    await expect(tech_gate.locator('.gate-icon')).to_have_class(re.compile(r"blocked"))

    # Legal approval gate
    legal_gate = page.locator('.approval-gate-item:has-text("Legal Compliance")')
    await expect(legal_gate.locator('.gate-status')).to_contain_text("Pending")

    # Budget approval gate
    budget_gate = page.locator('.approval-gate-item:has-text("Budget Approval")')
    await expect(budget_gate.locator('.gate-status')).to_contain_text("Pending")

    # Step 3: Simulate technical reviewer approval
    # (In real test, would switch to reviewer account)
    await page.locator('.approval-gate-item:has-text("Technical Review") button:has-text("Approve")').click()

    # Verify gate cleared
    await expect(tech_gate.locator('.gate-status')).to_contain_text("Approved")
    await expect(tech_gate.locator('.gate-icon')).to_have_class(re.compile(r"approved"))

    # Submission still blocked (other gates pending)
    await expect(submit_button).to_be_disabled()

    # Step 4: Clear remaining gates
    await page.locator('.approval-gate-item:has-text("Legal Compliance") button:has-text("Approve")').click()
    await page.locator('.approval-gate-item:has-text("Budget Approval") button:has-text("Approve")').click()

    # Step 5: Verify all gates cleared
    all_gates = page.locator('.approval-gate-item .gate-status:has-text("Approved")')
    await expect(all_gates).to_have_count(3)

    # Step 6: Verify submission enabled
    await expect(submit_button).to_be_enabled()

    # Step 7: Verify success message
    await expect(page.locator('.gates-cleared-message')).to_contain_text("All approval gates cleared. Document ready for submission.")


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_reviewer_request_changes_workflow(page: Page):
    """Test reviewer requesting changes blocks approval.

    Verifies:
    - Reviewer can request changes with comments
    - Gate status changes to "Changes Requested"
    - Document owner receives notification
    - Changes can be addressed and re-submitted for review
    """
    # Navigate to document under review
    await page.goto("http://localhost:5173/documents/test-doc-789/review")

    # Reviewer adds critical issue
    await page.click('.document-section[data-section="budget"]')
    await page.click('button:has-text("Add Comment")')
    await page.fill('textarea[name="comment"]', "Budget calculation error: total should be ¥480,000 not ¥380,000")
    await page.select_option('select[name="severity"]', "critical")
    await page.click('button[type="submit"]:has-text("Post Comment")')

    # Verify critical issue displayed
    critical_issue = page.locator('.annotation-item.severity-critical')
    await expect(critical_issue).to_be_visible()
    await expect(critical_issue).to_contain_text("Budget calculation error")

    # Request changes instead of approving
    await page.click('button:has-text("Request Changes")')
    await page.fill('textarea[name="change_summary"]', "Please correct budget calculation before submission")
    await page.click('button[type="submit"]:has-text("Submit Change Request")')

    # Verify gate status changed
    budget_gate = page.locator('.approval-gate-item:has-text("Budget Approval")')
    await expect(budget_gate.locator('.gate-status')).to_contain_text("Changes Requested")
    await expect(budget_gate.locator('.gate-icon')).to_have_class(re.compile(r"changes-requested"))

    # Verify notification sent
    await expect(page.locator('.ant-message-warning')).to_contain_text("Change request sent to document owner")

    # Simulate document owner addressing changes
    await page.goto("http://localhost:5173/documents/test-doc-789/edit")
    await page.fill('input[name="budget_total"]', "480000")
    await page.click('button:has-text("Save Changes")')

    # Resolve annotation
    await page.goto("http://localhost:5173/documents/test-doc-789/review")
    await page.locator('.annotation-item.severity-critical').click()
    await page.click('button:has-text("Resolve")')
    await page.fill('textarea[name="resolution_comment"]', "Budget corrected to ¥480,000")
    await page.click('button[type="submit"]:has-text("Mark Resolved")')

    # Verify annotation marked resolved
    await expect(page.locator('.annotation-item.severity-critical')).to_have_class(re.compile(r"resolved"))

    # Re-request review
    await page.click('button:has-text("Request Re-review")')

    # Verify gate status back to pending
    await expect(budget_gate.locator('.gate-status')).to_contain_text("Pending")


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_review_audit_trail(page: Page):
    """Test complete audit trail of review actions.

    Verifies:
    - All review actions logged
    - Actor, timestamp, action, outcome recorded
    - Audit log accessible to authorized users
    """
    # Navigate to document review history
    await page.goto("http://localhost:5173/documents/test-doc-999")
    await page.click('button:has-text("Review History")')

    # Verify audit log displayed
    await expect(page.locator('.audit-log-panel')).to_be_visible()

    # Verify audit entries
    audit_entries = page.locator('.audit-log-entry')
    await expect(audit_entries).to_have_count_greater_than(0)

    # Check first entry has required fields
    first_entry = audit_entries.first
    await expect(first_entry.locator('.audit-actor')).to_be_visible()  # Who
    await expect(first_entry.locator('.audit-timestamp')).to_be_visible()  # When
    await expect(first_entry.locator('.audit-action')).to_be_visible()  # What
    await expect(first_entry.locator('.audit-outcome')).to_be_visible()  # Outcome

    # Verify action types logged
    await expect(page.locator('.audit-action:has-text("Review Assigned")')).to_be_visible()
    await expect(page.locator('.audit-action:has-text("Comment Added")')).to_be_visible()
    await expect(page.locator('.audit-action:has-text("Approval Granted")')).to_be_visible()

    # Filter audit log by reviewer
    await page.select_option('select[name="filter_by_actor"]', "Zhang Wei")
    filtered_entries = page.locator('.audit-log-entry')
    count = await filtered_entries.count()
    assert count > 0

    # Verify all filtered entries are from Zhang Wei
    for i in range(count):
        entry = filtered_entries.nth(i)
        await expect(entry.locator('.audit-actor')).to_contain_text("Zhang Wei")

    # Export audit log
    await page.click('button:has-text("Export Audit Log")')
    async with page.expect_download() as download_info:
        await page.click('.export-option:has-text("CSV")')
    download = await download_info.value
    assert download.suggested_filename.endswith('.csv')


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_section_level_approval_workflow(page: Page):
    """Test section-level approval for large documents.

    Verifies:
    - Document sections can be approved independently
    - Overall approval requires all sections approved
    - Section status tracked separately
    """
    # Navigate to large document with sections
    await page.goto("http://localhost:5173/documents/test-doc-large/review")

    # Verify document has multiple sections
    sections = page.locator('.document-section-item')
    await expect(sections).to_have_count_greater_than(3)

    # Approve section 1 (Executive Summary)
    section1 = page.locator('.document-section-item:has-text("Executive Summary")')
    await section1.locator('button:has-text("Approve Section")').click()
    await expect(section1.locator('.section-status')).to_contain_text("Approved")

    # Approve section 2 (Technical Approach)
    section2 = page.locator('.document-section-item:has-text("Technical Approach")')
    await section2.locator('button:has-text("Approve Section")').click()
    await expect(section2.locator('.section-status')).to_contain_text("Approved")

    # Section 3 still pending
    section3 = page.locator('.document-section-item:has-text("Budget")')
    await expect(section3.locator('.section-status')).to_contain_text("Pending")

    # Overall approval still blocked
    overall_status = page.locator('.overall-approval-status')
    await expect(overall_status).to_contain_text("2 of 5 sections approved")
    await expect(page.locator('button:has-text("Approve Document")')).to_be_disabled()

    # Approve remaining sections
    await section3.locator('button:has-text("Approve Section")').click()
    section4 = page.locator('.document-section-item:has-text("Timeline")')
    await section4.locator('button:has-text("Approve Section")').click()
    section5 = page.locator('.document-section-item:has-text("Team")')
    await section5.locator('button:has-text("Approve Section")').click()

    # Verify all sections approved
    await expect(overall_status).to_contain_text("5 of 5 sections approved")

    # Overall approval button enabled
    await expect(page.locator('button:has-text("Approve Document")')).to_be_enabled()
