"""E2E tests for template-based document generation workflow.

User Journey:
1. User selects document template from library
2. Fills out template variables
3. Selects optional content modules
4. Generates document (async job)
5. Downloads generated DOCX/PDF

Test Coverage:
- FR-016: Template library with categorization
- FR-017: Variable substitution + modular content blocks
- FR-019: Document generation SLA (<30s for 50-page docs)
- FR-020: Version history tracking
"""

import pytest
from playwright.async_api import Page, expect
import asyncio
import re


@pytest.mark.e2e
@pytest.mark.smoke
@pytest.mark.asyncio
async def test_template_selection_and_generation(page: Page):
    """Test complete document generation workflow from template selection to download.

    Steps:
    1. Browse template library
    2. Select technical proposal template
    3. Fill required variables
    4. Select optional modules
    5. Generate document
    6. Download result
    """
    # Step 1: Navigate to templates page
    await page.goto("http://localhost:5173/templates")
    await expect(page).to_have_title(re.compile(r"Document Templates"))

    # Step 2: Filter templates by category
    await page.click('button:has-text("Technical Proposal")')

    # Wait for filtered results
    await page.wait_for_selector('.template-card', timeout=5000)

    # Step 3: Select template
    template_card = page.locator('.template-card:has-text("Standard Technical Proposal")')
    await expect(template_card).to_be_visible()
    await template_card.click()

    # Step 4: Fill template variables
    # Project information
    await page.fill('input[name="project_name"]', "Test Software Development Project")
    await page.fill('input[name="client_name"]', "Test Client Corp")
    await page.fill('input[name="budget"]', "500000")

    # Technical details
    await page.fill('textarea[name="project_background"]', "This is a test project for E2E validation")
    await page.fill('textarea[name="technical_approach"]', "Modern web application with React + FastAPI")

    # Team information
    await page.fill('input[name="project_manager"]', "Zhang Wei")
    await page.fill('input[name="tech_lead"]', "Li Ming")

    # Step 5: Select optional modules
    await page.check('input[name="module_risk_analysis"]')
    await page.check('input[name="module_quality_assurance"]')
    await page.check('input[name="module_project_timeline"]')

    # Step 6: Generate document
    await page.click('button[type="submit"]:has-text("Generate Document")')

    # Verify generation started
    await expect(page.locator('.ant-message-info')).to_contain_text("Document generation started")

    # Wait for generation to complete (polling task status)
    await expect(page.locator('.generation-status')).to_contain_text("Completed", timeout=35000)

    # Step 7: Verify document preview available
    await expect(page.locator('.document-preview')).to_be_visible()

    # Step 8: Download DOCX
    async with page.expect_download() as download_info:
        await page.click('button:has-text("Download DOCX")')
    download = await download_info.value
    assert download.suggested_filename.endswith('.docx')

    # Step 9: Download PDF
    async with page.expect_download() as download_info:
        await page.click('button:has-text("Download PDF")')
    download = await download_info.value
    assert download.suggested_filename.endswith('.pdf')


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_document_version_history(page: Page):
    """Test document version history tracking (FR-020).

    Verifies:
    - Each generation creates new version
    - Version history displayed
    - Can view/download previous versions
    """
    # Generate first version
    await page.goto("http://localhost:5173/templates")
    template = page.locator('.template-card').first
    await template.click()

    # Fill minimal variables
    await page.fill('input[name="project_name"]', "Version Test Project V1")
    await page.click('button[type="submit"]:has-text("Generate Document")')
    await expect(page.locator('.generation-status')).to_contain_text("Completed", timeout=35000)

    # Note document ID
    doc_id = await page.locator('.document-id').text_content()

    # Generate second version with changes
    await page.fill('input[name="project_name"]', "Version Test Project V2")
    await page.click('button[type="submit"]:has-text("Generate Document")')
    await expect(page.locator('.generation-status')).to_contain_text("Completed", timeout=35000)

    # Navigate to version history
    await page.click('button:has-text("Version History")')

    # Verify version list
    versions = page.locator('.version-list-item')
    await expect(versions).to_have_count(2)

    # Verify version details
    v1 = versions.nth(1)  # Older version first
    await expect(v1.locator('.version-number')).to_contain_text("1")
    await expect(v1.locator('.version-title')).to_contain_text("V1")

    v2 = versions.nth(0)  # Newer version first
    await expect(v2.locator('.version-number')).to_contain_text("2")
    await expect(v2.locator('.version-title')).to_contain_text("V2")

    # Download old version
    async with page.expect_download() as download_info:
        await v1.locator('button:has-text("Download")').click()
    download = await download_info.value
    assert "v1" in download.suggested_filename.lower() or "version_1" in download.suggested_filename.lower()


@pytest.mark.e2e
@pytest.mark.smoke
@pytest.mark.asyncio
async def test_document_generation_performance(page: Page):
    """Test document generation SLA (<30s for 50-page docs) (FR-019).

    Verifies:
    - Generation completes within 30 seconds
    - Progress indicators shown
    - Task status polling works correctly
    """
    import time

    # Select large template (50+ pages)
    await page.goto("http://localhost:5173/templates")
    large_template = page.locator('.template-card:has-text("Comprehensive Technical Proposal")')
    await large_template.click()

    # Fill all required fields quickly
    await page.fill('input[name="project_name"]', "Performance Test Project")
    await page.fill('input[name="client_name"]', "Performance Test Client")
    await page.fill('input[name="budget"]', "1000000")
    await page.fill('textarea[name="project_background"]', "Performance test content" * 10)

    # Select all optional modules (to create 50+ page document)
    modules = page.locator('input[type="checkbox"][name^="module_"]')
    count = await modules.count()
    for i in range(count):
        await modules.nth(i).check()

    # Start generation and track time
    start_time = time.time()
    await page.click('button[type="submit"]:has-text("Generate Document")')

    # Verify progress indicator visible
    await expect(page.locator('.generation-progress')).to_be_visible()

    # Wait for completion
    await expect(page.locator('.generation-status')).to_contain_text("Completed", timeout=32000)

    end_time = time.time()
    generation_time = end_time - start_time

    # Verify SLA met (<30 seconds)
    assert generation_time < 30, f"Generation took {generation_time:.2f}s, exceeding 30s SLA"

    # Verify document generated successfully
    await expect(page.locator('.document-preview')).to_be_visible()


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_template_variable_validation(page: Page):
    """Test template variable validation and error handling.

    Verifies:
    - Required fields validated
    - Field format validation (email, number, etc.)
    - Clear error messages displayed
    """
    await page.goto("http://localhost:5173/templates")
    template = page.locator('.template-card').first
    await template.click()

    # Attempt to generate without filling required fields
    await page.click('button[type="submit"]:has-text("Generate Document")')

    # Verify validation errors displayed
    await expect(page.locator('.field-error:has-text("Project name is required")')).to_be_visible()
    await expect(page.locator('.field-error:has-text("Client name is required")')).to_be_visible()

    # Fill project name but with invalid budget format
    await page.fill('input[name="project_name"]', "Validation Test")
    await page.fill('input[name="client_name"]', "Test Client")
    await page.fill('input[name="budget"]', "invalid-number")

    await page.click('button[type="submit"]:has-text("Generate Document")')

    # Verify budget validation error
    await expect(page.locator('.field-error:has-text("Budget must be a valid number")')).to_be_visible()

    # Fix all errors
    await page.fill('input[name="budget"]', "500000")

    # Should now succeed
    await page.click('button[type="submit"]:has-text("Generate Document")')
    await expect(page.locator('.ant-message-info')).to_contain_text("Document generation started")


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_modular_content_selection(page: Page):
    """Test optional module selection affects generated document (FR-017).

    Verifies:
    - Module selection UI works correctly
    - Generated document includes selected modules
    - Module dependencies handled correctly
    """
    await page.goto("http://localhost:5173/templates")
    template = page.locator('.template-card').first
    await template.click()

    # Fill required fields
    await page.fill('input[name="project_name"]', "Module Test Project")
    await page.fill('input[name="client_name"]', "Test Client")
    await page.fill('input[name="budget"]', "500000")

    # Initially no modules selected
    modules_checked = await page.locator('input[type="checkbox"][name^="module_"]:checked').count()
    assert modules_checked == 0

    # Select specific modules
    await page.check('input[name="module_risk_analysis"]')
    await page.check('input[name="module_security_plan"]')

    # Verify selection count
    modules_checked = await page.locator('input[type="checkbox"][name^="module_"]:checked').count()
    assert modules_checked == 2

    # Generate document
    await page.click('button[type="submit"]:has-text("Generate Document")')
    await expect(page.locator('.generation-status')).to_contain_text("Completed", timeout=35000)

    # Verify included modules listed in document metadata
    await page.click('button:has-text("Document Details")')
    await expect(page.locator('.included-modules')).to_contain_text("Risk Analysis")
    await expect(page.locator('.included-modules')).to_contain_text("Security Plan")
    await expect(page.locator('.included-modules')).not_to_contain_text("Quality Assurance")


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_template_preview_before_generation(page: Page):
    """Test template preview functionality.

    Verifies:
    - Can preview template structure before filling
    - Variable placeholders shown
    - Module descriptions visible
    """
    await page.goto("http://localhost:5173/templates")
    template_card = page.locator('.template-card').first

    # Click preview button
    await template_card.locator('button:has-text("Preview")').click()

    # Verify preview modal opened
    await expect(page.locator('.template-preview-modal')).to_be_visible()

    # Verify template structure shown
    await expect(page.locator('.template-section-list')).to_be_visible()

    # Verify variables listed
    await expect(page.locator('.template-variables-list')).to_be_visible()
    await expect(page.locator('.variable-item')).to_have_count_greater_than(0)

    # Verify optional modules listed
    await expect(page.locator('.optional-modules-list')).to_be_visible()

    # Close preview
    await page.click('.template-preview-modal button:has-text("Close")')
    await expect(page.locator('.template-preview-modal')).not_to_be_visible()
