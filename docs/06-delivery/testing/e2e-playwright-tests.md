# End-to-End (E2E) Playwright Tests

**Test Framework**: Playwright Python Async API
**Browser**: Chromium (headless/headed modes supported)
**Total Tests**: 35 E2E tests across 7 workflow categories (23 active + 12 pending frontend)
**Last Updated**: 2025-11-23

---

## Overview

The E2E test suite validates complete user journeys for the bid workflow management system using browser automation. Tests verify frontend-backend integration, user interactions, real-time collaboration, and RPA submission workflows.

### Test Categories

| Category | Tests | Files | Functional Requirements | Status |
|----------|-------|-------|------------------------|--------|
| Document Generation | 6 | `test_document_generation_flow.py` | FR-016, FR-017, FR-019, FR-020 | ✅ Active |
| Subscription & Matching | 5 | `test_opportunity_subscription_flow.py` | FR-001, FR-003, FR-010, FR-011 | ✅ Active |
| Review & Approval | 6 | `test_review_approval_flow.py` | FR-022, FR-023, FR-024 | ✅ Active |
| Browser Automation (RPA) | 6 | `test_rpa_submission_flow.py` | FR-027, FR-028, FR-029 | ✅ Active |
| **Opportunity Conversion** | **4** | `test_opportunity_conversion_flow.py` | FR-006, FR-007 | ⏳ Pending Frontend |
| **Analytics Dashboards** | **5** | `test_analytics_dashboard_flow.py` | FR-032, FR-034 | ⏳ Pending Frontend |
| **Integration Workflows** | **3** | `test_end_to_end_integration_flow.py` | Cross-domain | ⏳ Pending Frontend |
| **Total** | **35** | **7 files** | **18 FRs** | **23 active + 12 pending** |

### Smoke Test Subset

**Purpose**: Quick validation of critical system functionality for CI/CD pipelines

**Smoke Tests** (8 critical user journeys marked with `@pytest.mark.smoke`):
1. `test_create_subscription_and_receive_notification` - Subscription creation and notification delivery
2. `test_subscription_filtering_and_logic` - AND logic enforcement (FR-011)
3. `test_template_selection_and_generation` - Document generation workflow
4. `test_document_generation_performance` - Performance SLA validation (<30s)
5. `test_review_assignment_and_parallel_workflow` - Parallel review workflow
6. `test_approval_gates_enforcement` - Approval gates blocking logic (FR-024)
7. `test_rpa_submission_successful_flow` - RPA submission end-to-end
8. `test_rpa_2fa_human_intervention` - 2FA human-in-loop handling

**Execution**:
```bash
# Run smoke tests only (requires frontend running)
RUN_E2E=1 PYTHONPATH=src pytest -m "e2e and smoke" -v
# Expected: 8 passed in ~5-8 minutes
```

---

## Test Infrastructure

### Playwright Configuration

**Location**: `backend/tests/conftest.py` (lines 344-415)

**Fixtures Provided**:
- `browser`: Function-scoped Chromium browser instance (pytest-asyncio compatible)
- `context`: Fresh browser context per test with Chinese locale (`zh-CN`, `Asia/Shanghai`)
- `page`: Primary fixture for E2E tests with 10s default timeout

**Configuration**:
- **Headless Mode**: Controlled via `HEADLESS` environment variable (default: `true`)
- **Slow Motion**: Debugging delays via `SLOW_MO` environment variable (default: `0`)
- **Viewport**: 1920x1080 desktop resolution
- **Locale**: Chinese (`zh-CN`) for bid platform testing
- **Timezone**: Asia/Shanghai

**Example Fixture Usage**:
```python
@pytest.mark.e2e
@pytest.mark.asyncio
async def test_opportunity_dashboard(page: Page):
    """Test opportunity list and filtering."""
    await page.goto("http://localhost:5173/opportunities")
    await expect(page.locator('.opportunity-list')).to_be_visible()
    # Test interactions...
```

---

## Test Files & Coverage

### 1. Document Generation Flow (6 tests)

**File**: `backend/tests/e2e/test_document_generation_flow.py`

**Functional Requirements**: FR-016 (Template Library), FR-017 (Modular Content), FR-019 (Performance SLA), FR-020 (Version History)

**Test Functions**:
1. `test_template_selection_and_generation`: Complete generation workflow (template → variables → modules → generate → download)
2. `test_document_version_history`: Version tracking across multiple generations
3. `test_document_generation_performance`: SLA validation (<30s for 50-page docs)
4. `test_template_variable_validation`: Input validation and error messages
5. `test_modular_content_selection`: Optional module selection affects output
6. `test_template_preview_before_generation`: Preview functionality before filling

**User Journeys**:
- Browse template library → select template → fill variables → generate → download DOCX/PDF
- Version history tracking with ability to view/download previous versions
- Performance validation with real-time progress indicators

**Technologies Tested**:
- Async document generation (Celery background jobs)
- Task status polling with <30s SLA
- DOCX and PDF download handling

---

### 2. Opportunity Subscription Flow (5 tests)

**File**: `backend/tests/e2e/test_opportunity_subscription_flow.py`

**Functional Requirements**: FR-001 (Opportunity Aggregation), FR-003 (Subscription Management), FR-010 (Weighted Scoring), FR-011 (AND Logic)

**Test Functions**:
1. `test_create_subscription_and_receive_notification`: End-to-end subscription workflow
2. `test_subscription_filtering_and_logic`: AND logic enforcement
3. `test_notification_delivery_channels`: DingTalk + Email + Calendar integration
4. `test_subscription_lifecycle_management`: Create → update → pause → resume → delete workflow
5. `test_weighted_match_scoring_display`: Match score visualization (keywords 40%, regions 30%, budget 30%)

**User Journeys**:
- Create subscription (keywords, regions, budget) → system aggregates opportunities → notifications sent → view matched opportunities
- Verify match score displayed with weighted scoring
- Notification delivery across multiple channels

**Technologies Tested**:
- Keyword/region/budget matching with weighted scoring
- AND logic enforcement for multi-condition filtering
- Real-time notification delivery (DingTalk, Email, Calendar)

---

### 3. Review & Approval Flow (6 tests)

**File**: `backend/tests/e2e/test_review_approval_flow.py`

**Functional Requirements**: FR-022 (Parallel Review), FR-023 (Real-time Collaboration), FR-024 (Approval Gates)

**Test Functions**:
1. `test_review_assignment_and_parallel_workflow`: Multi-reviewer assignment (tech/legal/finance)
2. `test_realtime_collaborative_annotations`: Yjs CRDT with <500ms latency
3. `test_approval_gates_enforcement`: Mandatory approval gates blocking submission
4. `test_reviewer_request_changes_workflow`: Request changes → resolve → re-review cycle
5. `test_review_audit_trail`: Complete audit log of all review actions
6. `test_section_level_approval_workflow`: Section-specific approval (tech/legal/finance sections)

**User Journeys**:
- Bid manager assigns reviewers → reviewers annotate in real-time (Yjs) → approve/request changes → approval gates control submission
- Multi-browser context simulation for concurrent reviewers

**Technologies Tested**:
- Yjs CRDT for real-time collaboration (<500ms sync latency)
- Approval gates with blocking logic (submission disabled until all gates cleared)
- Annotation severity (critical, high, medium, low) affecting gate status

---

### 4. RPA Submission Flow (6 tests)

**File**: `backend/tests/e2e/test_rpa_submission_flow.py`

**Functional Requirements**: FR-027 (RPA Automation), FR-028 (2FA Handling), FR-029 (Receipt Validation)

**Test Functions**:
1. `test_rpa_submission_successful_flow`: Complete RPA workflow (auth → upload → receipt)
2. `test_rpa_2fa_human_intervention`: Human-in-loop 2FA handling with stateful pause
3. `test_rpa_submission_error_handling`: Platform timeout and retry logic
4. `test_rpa_submission_progress_monitoring`: Real-time status tracking (Queued → In Progress → Completed)
5. `test_rpa_receipt_validation`: Receipt capture and validation with screenshot evidence
6. `test_rpa_multi_document_batch_submission`: Batch upload workflow for multiple documents

**User Journeys**:
- User initiates submission → RPA authenticates (with 2FA pause) → uploads documents → captures receipt → validates and updates status
- Monitor RPA execution progress with status indicators
- Human intervention for edge cases (2FA codes, CAPTCHA)

**Technologies Tested**:
- RPA authentication flow with stateful pause for 2FA (Redis-based state management)
- Document upload and form filling automation
- Receipt capture and validation with screenshot evidence
- Error handling and retry logic (exponential backoff)

**Important**: Uses **sandbox platforms only** to avoid production impact (per `docs/04-security-compliance/scraping_policy.md`)

---

### 5. Opportunity Conversion Flow (4 tests) ⏳ Pending Frontend

**File**: `backend/tests/e2e/test_opportunity_conversion_flow.py`

**Functional Requirements**: FR-006 (Opportunity → Tender Conversion), FR-007 (Post-Conversion Triggers)

**Test Functions**:
1. `test_manual_conversion_workflow`: Complete conversion workflow from opportunity detail to tender creation
2. `test_conversion_with_validation_errors`: Form validation for required fields and budget constraints
3. `test_conversion_rollback_on_trigger_failure`: Rollback when post-conversion triggers fail (calendar/team/checklist)
4. `test_batch_conversion_workflow`: Batch conversion of multiple opportunities with common parameters

**User Journeys**:
- View opportunity → click "Convert to Tender" → fill form (budget, manager, priority) → verify tender created → verify triggers executed (calendar entries, team assignment, checklist)
- Validation errors for missing required fields or budget exceeding 120% of opportunity budget
- Rollback behavior when post-conversion triggers fail (tender NOT created)
- Batch conversion with progress tracking and audit logging

**Technologies Tested**:
- Opportunity → Tender state transition with validation rules
- Post-conversion triggers (FR-007): calendar API integration, default team assignment, initial checklist creation
- Transaction rollback on trigger failures
- Batch operations with progress indicators

**Status**: ⏳ Marked with `@pytest.mark.skip(reason="Frontend not implemented - MVP scope deferred")` - ready to run when frontend is available

---

### 6. Analytics Dashboard Flow (5 tests) ⏳ Pending Frontend

**File**: `backend/tests/e2e/test_analytics_dashboard_flow.py`

**Functional Requirements**: FR-032 (Platform Health Monitoring), FR-034 (Budget Anomaly Detection)

**Test Functions**:
1. `test_platform_health_dashboard`: Platform health metrics (success rates, timeout rates, avg response time) with filtering
2. `test_rpa_intervention_queue_dashboard`: RPA intervention queue management (filtering, sorting, resolution workflow)
3. `test_subscription_match_rate_analytics`: Subscription-level match rate tracking and trend analysis
4. `test_budget_anomaly_detection_dashboard`: Budget outlier detection with z-score analysis and review workflow
5. `test_analytics_date_range_filtering`: Date range filtering consistency across all analytics dashboards

**User Journeys**:
- Navigate to platform health dashboard → view aggregate metrics → filter by platform → drill into platform-specific trends
- View RPA intervention queue → filter by type (auth challenge, timeout, manual) → resolve interventions with notes
- Analyze subscription match rates → identify low-performing subscriptions → view improvement suggestions
- Review budget anomalies → filter by severity (critical/warning) → mark as reviewed with justification
- Apply date range filters across dashboards and verify consistency

**Technologies Tested**:
- Platform health metrics calculation (success rate, timeout rate, response time)
- RPA intervention queue management with filtering and priority sorting
- Subscription analytics with match rate KPIs
- Budget anomaly detection using statistical analysis (z-score, deviation)
- Date range filtering with URL state synchronization

**Status**: ⏳ Marked with `@pytest.mark.skip(reason="Frontend not implemented - MVP scope deferred")` - ready to run when frontend is available

---

### 7. End-to-End Integration Flow (3 tests) ⏳ Pending Frontend

**File**: `backend/tests/e2e/test_end_to_end_integration_flow.py`

**Functional Requirements**: Cross-domain system integration validation

**Test Functions**:
1. `test_complete_opportunity_lifecycle`: Full journey from platform aggregation → subscription matching → notification → conversion → RPA submission → analytics tracking
2. `test_multi_platform_aggregation_integration`: Multi-platform aggregation with deduplication logic and cross-platform subscription matching
3. `test_notification_to_action_workflow`: Notification delivery → user clicks notification → views opportunity → converts to tender → receives confirmation → engagement metrics tracked

**User Journeys**:
- **Complete Lifecycle**: Trigger platform aggregation → verify opportunity ingested → subscription match notification sent → user converts to tender → RPA submits → analytics dashboard shows metrics
- **Multi-Platform Integration**: Aggregate from multiple platforms (Shanghai ZFCG, Beijing GGZY, Guangdong ZFCG) → verify deduplication (same tender from multiple sources) → verify subscription matching across platforms → check platform health metrics
- **Notification-Driven Workflow**: Receive subscription match notification → click notification → navigate to opportunity → convert to tender → receive confirmation notification → verify user engagement metrics tracked

**Technologies Tested**:
- Complete system integration across all service domains (opportunity management, notifications, conversion, RPA submission, analytics)
- Multi-platform aggregation orchestration with deduplication engine
- Notification delivery and user engagement tracking
- Cross-service data consistency and integrity
- End-to-end workflow observability with analytics

**Status**: ⏳ Marked with `@pytest.mark.skip(reason="Frontend not implemented - MVP scope deferred")` - ready to run when frontend is available

---

## Running E2E Tests

### Prerequisites

1. **Install Playwright**:
```bash
# Playwright Python package (in requirements.txt)
pip install playwright

# Install Chromium browser
playwright install chromium
```

2. **Start Frontend** (required):
```bash
cd frontend
npm run dev
# Frontend must be running at http://localhost:5173
```

3. **Start Backend** (required):
```bash
cd backend
uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8000
# Backend API must be running at http://localhost:8000
```

4. **Database Setup**:
```bash
createdb bid_workflow_test
# Test fixtures handle schema creation
```

---

### Execution Commands

**All E2E Tests (Headless)**:
```bash
cd backend
PYTHONPATH=src HEADLESS=true pytest tests/e2e/ -v --tb=short
# Expected: 23 passed + 12 skipped (35 total)
# Requires frontend/backend running for active tests
```

**Specific Test File**:
```bash
PYTHONPATH=src pytest tests/e2e/test_document_generation_flow.py -v
```

**Specific Test Function**:
```bash
PYTHONPATH=src pytest tests/e2e/test_rpa_submission_flow.py::test_rpa_2fa_human_intervention -v
```

**Headed Mode (Visual Debugging)**:
```bash
HEADLESS=false PYTHONPATH=src pytest tests/e2e/ -v
# Opens browser windows for visual inspection
```

**Slow Motion (1s delays between actions)**:
```bash
HEADLESS=false SLOW_MO=1000 PYTHONPATH=src pytest tests/e2e/ -v
# Useful for observing test behavior step-by-step
```

**Test Collection Only** (verify no syntax errors):
```bash
PYTHONPATH=src pytest tests/e2e/ --collect-only
# Should show: collected 35 items (23 active + 12 skipped)
```

**Active Tests Only** (exclude skipped):
```bash
PYTHONPATH=src pytest tests/e2e/ -m "e2e and not skip" -v
# Expected: 23 items (skipped tests excluded from collection)
```

**Skipped Tests Only** (pending frontend):
```bash
PYTHONPATH=src pytest tests/e2e/ -m "e2e and skip" -v --collect-only
# Should show: 12 items (conversion + analytics + integration tests)
```

---

### Current Status (MVP)

⚠️ **Frontend Not Implemented**: Active E2E tests (23) currently **fail** with `ERR_CONNECTION_REFUSED` because the frontend is out of MVP scope (per `docs/07-project/mvp-scope.md`). New tests (12) are marked with `@pytest.mark.skip` to keep CI green.

**Expected Behavior**:
```bash
$ PYTHONPATH=src HEADLESS=true pytest tests/e2e/ -v
# Result: 23 failed (active tests) + 12 skipped (pending frontend) = 35 total
# Active test failures are EXPECTED with ERR_CONNECTION_REFUSED - frontend not implemented
# Skipped tests will automatically activate once frontend is available
```

**Test Infrastructure Status**: ✅ Verified Working
- Playwright browser launches successfully in headless mode
- All fixtures configured correctly (browser, context, page)
- All 35 tests collect without syntax errors (pytest --collect-only)
- Active tests (23) ready to run once frontend is implemented
- Skipped tests (12) marked for future frontend implementation
- Smoke test subset (8) configured for quick validation

**Test Breakdown**:
- ✅ **23 Active Tests**: Existing workflow tests (will fail until frontend runs)
- ⏳ **12 Pending Tests**: New tests with skip markers (conversion, analytics, integration)
- 🔥 **8 Smoke Tests**: Critical subset for CI/CD quick validation

---

## CI/CD Integration

### Continuous Integration

**Test Execution in CI**:
```bash
# .github/workflows/e2e-tests.yml (example)
- name: Install Playwright
  run: |
    pip install playwright
    playwright install chromium

- name: Run E2E Tests
  run: |
    PYTHONPATH=src HEADLESS=true pytest tests/e2e/ -v --tb=short
  env:
    HEADLESS: true
```

**Requirements**:
- Frontend must be built and served (e.g., via `npm run build && npx serve -s dist -l 5173`)
- Backend must be running (e.g., `uvicorn src.api.main:app --host 0.0.0.0 --port 8000`)
- Test database must be available

---

## Test Maintenance

### Adding New E2E Tests

1. **Create test function** in appropriate file:
```python
@pytest.mark.e2e
@pytest.mark.asyncio
async def test_new_feature(page: Page):
    """Test description."""
    await page.goto("http://localhost:5173/new-feature")
    # Test implementation...
```

2. **Use Playwright selectors**:
```python
# Prefer accessible selectors
await page.get_by_role("button", name="Submit").click()
await page.get_by_label("Email").fill("test@example.com")
await page.get_by_text("Success").wait_for()

# CSS selectors when needed
await page.locator('.notification-badge').click()
```

3. **Use regex for flexible matching**:
```python
import re
await expect(page).to_have_title(re.compile(r"Dashboard"))
await expect(element).to_have_class(re.compile(r"active"))
```

4. **Follow async patterns**:
```python
# Always await Playwright operations
await page.goto(url)
await element.click()
await expect(locator).to_be_visible()
```

---

### Debugging Failed Tests

**1. Run in Headed Mode**:
```bash
HEADLESS=false pytest tests/e2e/test_file.py::test_function -v
```

**2. Add Slow Motion**:
```bash
HEADLESS=false SLOW_MO=1000 pytest tests/e2e/test_file.py::test_function -v
```

**3. Add Debugging Breakpoints**:
```python
async def test_feature(page: Page):
    await page.goto("http://localhost:5173")
    await page.pause()  # Opens Playwright Inspector
    # Continue debugging interactively...
```

**4. Take Screenshots on Failure**:
```python
try:
    await expect(element).to_be_visible()
except Exception:
    await page.screenshot(path="failure.png")
    raise
```

---

## Best Practices

### Test Design

✅ **Do**:
- Test complete user journeys, not individual actions
- Use semantic selectors (role, label, text) over CSS when possible
- Verify expected outcomes with explicit assertions
- Use fixtures for common setup (browser, context, page)
- Mark tests with `@pytest.mark.e2e` for categorization

❌ **Don't**:
- Rely on implementation details (CSS classes may change)
- Use arbitrary `sleep()` - prefer `wait_for()` and `expect()`
- Test backend API logic in E2E tests (use integration tests instead)
- Share state between tests (use function-scoped fixtures)

### Performance

- **Parallelize tests** with `pytest-xdist` when possible
- **Reuse browser contexts** only when test isolation isn't required
- **Use headless mode** in CI/CD for faster execution
- **Set appropriate timeouts** for network-dependent operations

### Reliability

- **Handle race conditions** with `expect()` and `wait_for()`
- **Implement retry logic** for flaky network operations
- **Use stable selectors** that won't break with minor UI changes
- **Isolate tests** - each test should run independently

---

## Related Documentation

- [Testing Strategy](./strategy.md) - Overall testing approach and philosophy
- [Quickstart Guide](../dev-ops/quickstart.md) - Local development environment setup
- [API Guidelines](../api/api-guidelines.md) - Backend API testing standards
- [RPA Playbooks](../../../05-automation/rpa/platform_playbooks/) - RPA automation specifications
- [Scraping Policy](../../../04-security-compliance/scraping_policy.md) - Compliance requirements for RPA

---

## Troubleshooting

### Common Issues

**Issue**: `ERR_CONNECTION_REFUSED at http://localhost:5173`
**Solution**: Start frontend dev server: `cd frontend && npm run dev`

**Issue**: `BrowserType.launch: Executable doesn't exist`
**Solution**: Install Playwright browsers: `playwright install chromium`

**Issue**: `ScopeMismatch: You tried to access the function scoped fixture`
**Solution**: Already fixed - browser fixture is function-scoped for pytest-asyncio compatibility

**Issue**: Tests timeout waiting for elements
**Solution**: Increase timeout in test: `page.set_default_timeout(30000)` or check if frontend is responding

**Issue**: `regex` module not found
**Solution**: Import `re` module: `import re` at top of test file

---

## Version History

| Date | Version | Changes |
|------|---------|---------|
| 2025-11-13 | 1.0 | Initial E2E test documentation - 23 tests across 4 workflows |
| 2025-11-23 | 1.1 | Added 12 new tests (conversion, analytics, integration) + smoke test subset - 35 total tests |

For detailed implementation history, see `backend/claudedocs/T128_e2e_playwright_tests_summary.md` (internal task documentation).

**Version 1.1 Updates**:
- Added 3 new test files with `@pytest.mark.skip` markers (pending frontend)
- Configured smoke test subset (8 critical tests) for CI/CD
- Updated pytest.ini with smoke marker definition
- Extended testing strategy documentation with smoke testing approach
- Total test count: 35 (23 active + 12 pending frontend)
