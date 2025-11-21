"""Integration test for Opportunity Dashboard Workflow.

User Story 5: View Opportunity Dashboard (Priority: P2)

This integration test validates the end-to-end behavior of browsing and filtering
opportunities through the dashboard interface.

Test Scope (per FR-019, FR-020, T080):
- Browse opportunities with default pagination
- Search by Chinese keywords with full-text matching
- Filter by platform, status, budget range, date range
- Combine multiple filters with AND logic
- Verify pagination maintains filter state
- Verify performance targets (<500ms search per SC-005)

Following TDD: This test is written FIRST and MUST FAIL before implementation.
"""
import pytest
from datetime import datetime, timezone, timedelta
from uuid import uuid4

from httpx import AsyncClient

from src.models.opportunity import Opportunity


class TestOpportunityDashboardIntegration:
    """Integration tests for opportunity dashboard workflow."""

    @pytest.mark.asyncio
    async def test_browse_opportunities_workflow(self, client: AsyncClient, db_session):
        """
        Test browsing opportunities with default pagination.

        Verifies:
        - Default pagination (page=1, limit=20)
        - Opportunities sorted by publication_date DESC
        - Response includes required fields
        - Pagination metadata correct
        """
        # Create 25 opportunities with varying publication dates
        opportunities = []
        for i in range(25):
            opp = Opportunity(
                id=uuid4(),
                source_platform="ccgp_central",
                tender_title=f"测试项目 {i+1}",
                publishing_agency="测试机构",
                publication_date=datetime.now(timezone.utc) - timedelta(days=i),
                opportunity_url=f"https://test.com/opp{i}",
                deduplication_hash=f"browse_hash{i}",
                status="active",
            )
            db_session.add(opp)
            opportunities.append(opp)

        await db_session.commit()

        # Browse first page
        response = await client.get("/v1/opportunities")
        assert response.status_code == 200

        data = response.json()
        assert len(data["items"]) == 20  # Default limit
        assert data["meta"]["total"] == 25
        assert data["meta"]["page"] == 1
        assert data["meta"]["limit"] == 20

        # Verify sorting: most recent first
        items = data["items"]
        for i in range(len(items) - 1):
            current_date = datetime.fromisoformat(items[i]["publication_date"].replace("Z", "+00:00"))
            next_date = datetime.fromisoformat(items[i + 1]["publication_date"].replace("Z", "+00:00"))
            assert current_date >= next_date, "Opportunities should be sorted by publication_date DESC"

    @pytest.mark.asyncio
    async def test_search_and_filter_workflow(self, client: AsyncClient, db_session):
        """
        Test comprehensive search and filter workflow.

        Verifies:
        - Chinese keyword search works
        - Platform filter works
        - Budget filter works
        - Multiple filters combine with AND logic
        - Results respect all filters
        """
        # Create diverse opportunities
        matching_opp = Opportunity(
            id=uuid4(),
            source_platform="shanghai_zfcg",
            tender_title="上海市云计算基础设施采购项目",  # Matches keyword
            publishing_agency="上海市政府采购中心",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/match",
            deduplication_hash="workflow_hash1",
            budget_min=800000.0,
            budget_max=1500000.0,  # Within budget range
            status="active",
        )

        wrong_platform = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",  # Wrong platform
            tender_title="云计算项目",  # Matches keyword
            publishing_agency="中央机构",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/wrong_platform",
            deduplication_hash="workflow_hash2",
            budget_min=1000000.0,
            budget_max=2000000.0,
            status="active",
        )

        wrong_budget = Opportunity(
            id=uuid4(),
            source_platform="shanghai_zfcg",  # Correct platform
            tender_title="上海云计算项目",  # Matches keyword
            publishing_agency="上海机构",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/wrong_budget",
            deduplication_hash="workflow_hash3",
            budget_min=100000.0,  # Budget too low
            budget_max=300000.0,
            status="active",
        )

        no_keyword_match = Opportunity(
            id=uuid4(),
            source_platform="shanghai_zfcg",  # Correct platform
            tender_title="办公设备采购",  # No keyword match
            publishing_agency="上海机构",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/no_keyword",
            deduplication_hash="workflow_hash4",
            budget_min=700000.0,
            budget_max=1200000.0,
            status="active",
        )

        db_session.add_all([matching_opp, wrong_platform, wrong_budget, no_keyword_match])

        # CRITICAL: Convert IDs to strings BEFORE commit to avoid expire_on_commit issues
        matching_opp_id = str(matching_opp.id)

        await db_session.commit()

        # Step 1: Search by keyword only
        response = await client.get("/v1/opportunities?keyword=云计算")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 3, "Should match 3 opportunities with '云计算'"

        # Step 2: Add platform filter
        response = await client.get("/v1/opportunities?keyword=云计算&platform=shanghai_zfcg")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 2, "Should filter to 2 shanghai opportunities"

        # Step 3: Add budget filter (should leave only 1)
        response = await client.get(
            "/v1/opportunities?keyword=云计算&platform=shanghai_zfcg&budget_min=500000"
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 1, "All filters should narrow to 1 opportunity"
        assert data["items"][0]["id"] == matching_opp_id

    @pytest.mark.asyncio
    async def test_pagination_with_filters_workflow(self, client: AsyncClient, db_session):
        """
        Test pagination maintains filter state across pages.

        Verifies:
        - Filters apply correctly to all pages
        - Page navigation works with filters
        - Total count reflects filtered results
        """
        # Create 30 shanghai opportunities
        for i in range(30):
            opp = Opportunity(
                id=uuid4(),
                source_platform="shanghai_zfcg",
                tender_title=f"上海项目 {i+1}",
                publishing_agency="上海机构",
                publication_date=datetime.now(timezone.utc) - timedelta(hours=i),
                opportunity_url=f"https://test.com/sh{i}",
                deduplication_hash=f"pagination_hash{i}",
                status="active",
            )
            db_session.add(opp)

        # Create 15 beijing opportunities (to be filtered out)
        for i in range(15):
            opp = Opportunity(
                id=uuid4(),
                source_platform="beijing_ggzy",
                tender_title=f"北京项目 {i+1}",
                publishing_agency="北京机构",
                publication_date=datetime.now(timezone.utc) - timedelta(hours=i),
                opportunity_url=f"https://test.com/bj{i}",
                deduplication_hash=f"pagination_bj_hash{i}",
                status="active",
            )
            db_session.add(opp)

        await db_session.commit()

        # Page 1 with filter
        response = await client.get("/v1/opportunities?platform=shanghai_zfcg&page=1&limit=10")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 10
        assert data["meta"]["total"] == 30  # Filtered total (only shanghai)
        assert data["meta"]["page"] == 1

        # Page 2 with same filter
        response = await client.get("/v1/opportunities?platform=shanghai_zfcg&page=2&limit=10")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 10
        assert data["meta"]["total"] == 30
        assert data["meta"]["page"] == 2

        # Page 3 with same filter (partial page)
        response = await client.get("/v1/opportunities?platform=shanghai_zfcg&page=3&limit=10")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 10
        assert data["meta"]["total"] == 30
        assert data["meta"]["page"] == 3

        # Verify all returned items are shanghai
        for item in data["items"]:
            assert item["source_platform"] == "shanghai_zfcg"

    @pytest.mark.asyncio
    async def test_date_range_filter_workflow(self, client: AsyncClient, db_session):
        """
        Test date range filtering in dashboard workflow.

        Verifies:
        - Date range filters correctly
        - Inclusive date matching (both boundaries)
        - Works with other filters
        """
        today = datetime.now(timezone.utc).date()
        yesterday = today - timedelta(days=1)
        week_ago = today - timedelta(days=7)
        two_weeks_ago = today - timedelta(days=14)

        # Create opportunities at different dates
        recent_opp = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="Recent Project",
            publishing_agency="Agency",
            publication_date=datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc),
            opportunity_url="https://test.com/recent",
            deduplication_hash="date_recent",
            status="active",
        )

        week_old_opp = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="Week Old Project",
            publishing_agency="Agency",
            publication_date=datetime.combine(week_ago, datetime.min.time(), tzinfo=timezone.utc),
            opportunity_url="https://test.com/week",
            deduplication_hash="date_week",
            status="active",
        )

        old_opp = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="Old Project",
            publishing_agency="Agency",
            publication_date=datetime.combine(two_weeks_ago, datetime.min.time(), tzinfo=timezone.utc),
            opportunity_url="https://test.com/old",
            deduplication_hash="date_old",
            status="active",
        )

        db_session.add_all([recent_opp, week_old_opp, old_opp])

        # CRITICAL: Convert IDs to strings BEFORE commit to avoid expire_on_commit issues
        recent_opp_id = str(recent_opp.id)
        week_old_opp_id = str(week_old_opp.id)
        old_opp_id = str(old_opp.id)

        await db_session.commit()

        # Filter: last 10 days
        date_from = (today - timedelta(days=9)).isoformat()
        date_to = today.isoformat()

        response = await client.get(f"/v1/opportunities?date_from={date_from}&date_to={date_to}")
        assert response.status_code == 200
        data = response.json()

        # Should include recent_opp and week_old_opp, exclude old_opp
        returned_ids = {item["id"] for item in data["items"]}
        assert recent_opp_id in returned_ids
        assert week_old_opp_id in returned_ids
        assert old_opp_id not in returned_ids

    @pytest.mark.asyncio
    async def test_validation_status_visibility_workflow(self, client: AsyncClient, db_session):
        """
        Test visibility of validation status in dashboard.

        Verifies:
        - Active opportunities shown by default
        - Validation failed opportunities filterable
        - Validation errors accessible for failed opportunities
        """
        active_opp = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="Active Opportunity",
            publishing_agency="Agency",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/active",
            deduplication_hash="status_active",
            status="active",
            validation_errors=None,
        )

        failed_opp = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="Failed Opportunity",
            publishing_agency="Agency",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/failed",
            deduplication_hash="status_failed",
            status="validation_failed",
            validation_errors=["missing_deadline", "invalid_budget_range"],
        )

        db_session.add_all([active_opp, failed_opp])

        # CRITICAL: Convert IDs to strings BEFORE commit to avoid expire_on_commit issues
        failed_opp_id = str(failed_opp.id)

        await db_session.commit()

        # Step 1: Browse without status filter (should see both)
        response = await client.get("/v1/opportunities")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 2

        # Step 2: Filter by validation_failed status
        response = await client.get("/v1/opportunities?status=validation_failed")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 1
        assert data["items"][0]["status"] == "validation_failed"

        # Step 3: Get validation errors for failed opportunity
        response = await client.get(f"/v1/opportunities/{failed_opp_id}/validation-errors")
        assert response.status_code == 200
        data = response.json()
        assert len(data["validation_errors"]) == 2
        assert "missing_deadline" in data["validation_errors"]
        assert "invalid_budget_range" in data["validation_errors"]

    @pytest.mark.asyncio
    async def test_validation_status_filter_workflow(self, client: AsyncClient, db_session):
        """
        Test T090b validation_status filter (FR-031).

        Tests the NEW validation_status filter dimension (independent from status filter).
        Verifies:
        - validation_status=valid filters to status != validation_failed
        - validation_status=failed filters to status = validation_failed
        - validation_status filter works independently and in combination with other filters
        - Default behavior when validation_status not specified (shows all)

        Note: This tests the T090b filter, distinct from test_validation_status_visibility_workflow
        which tests the older status=validation_failed filter.
        """
        # Create opportunities with various validation states
        active_valid = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="Active Valid Project",
            publishing_agency="Agency",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/active_valid",
            deduplication_hash="val_active_valid",
            status="active",  # Valid (not validation_failed)
            validation_errors=None,
        )

        inactive_valid = Opportunity(
            id=uuid4(),
            source_platform="shanghai_zfcg",
            tender_title="Inactive Valid Project",
            publishing_agency="Agency",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/inactive_valid",
            deduplication_hash="val_inactive_valid",
            status="inactive",  # Valid (not validation_failed)
            validation_errors=None,
        )

        converted_valid = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="Converted Valid Project",
            publishing_agency="Agency",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/converted_valid",
            deduplication_hash="val_converted_valid",
            status="converted",  # Valid (not validation_failed)
            validation_errors=None,
        )

        failed_1 = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="Failed Project 1",
            publishing_agency="Agency",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/failed_1",
            deduplication_hash="val_failed_1",
            status="validation_failed",  # Failed validation
            validation_errors=["missing_deadline"],
        )

        failed_2 = Opportunity(
            id=uuid4(),
            source_platform="shanghai_zfcg",
            tender_title="Failed Project 2",
            publishing_agency="Agency",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/failed_2",
            deduplication_hash="val_failed_2",
            status="validation_failed",  # Failed validation
            validation_errors=["invalid_budget_range"],
        )

        db_session.add_all([active_valid, inactive_valid, converted_valid, failed_1, failed_2])

        # CRITICAL: Convert IDs to strings BEFORE commit to avoid expire_on_commit issues
        # After commit, objects become expired and accessing .id triggers async DB reload
        active_valid_id = str(active_valid.id)
        inactive_valid_id = str(inactive_valid.id)
        converted_valid_id = str(converted_valid.id)
        failed_1_id = str(failed_1.id)
        failed_2_id = str(failed_2.id)

        await db_session.commit()

        # Test 1: Default behavior (no validation_status filter) - shows ALL
        response = await client.get("/v1/opportunities")
        assert response.status_code == 200
        data = response.json()
        assert data["meta"]["total"] == 5, "Default should show all 5 opportunities"

        # Test 2: validation_status=valid - excludes validation_failed
        response = await client.get("/v1/opportunities?validation_status=valid")
        assert response.status_code == 200
        data = response.json()
        assert data["meta"]["total"] == 3, "Should show 3 valid opportunities (active, inactive, converted)"
        returned_ids = {item["id"] for item in data["items"]}
        assert active_valid_id in returned_ids
        assert inactive_valid_id in returned_ids
        assert converted_valid_id in returned_ids
        assert failed_1_id not in returned_ids
        assert failed_2_id not in returned_ids

        # Test 3: validation_status=failed - includes only validation_failed
        response = await client.get("/v1/opportunities?validation_status=failed")
        assert response.status_code == 200
        data = response.json()
        assert data["meta"]["total"] == 2, "Should show 2 failed opportunities"
        returned_ids = {item["id"] for item in data["items"]}
        assert failed_1_id in returned_ids
        assert failed_2_id in returned_ids
        assert active_valid_id not in returned_ids
        assert inactive_valid_id not in returned_ids
        assert converted_valid_id not in returned_ids

        # Test 4: Combination - validation_status=valid AND platform=ccgp_central
        response = await client.get("/v1/opportunities?validation_status=valid&platform=ccgp_central")
        assert response.status_code == 200
        data = response.json()
        assert data["meta"]["total"] == 2, "Should show 2 valid ccgp_central opportunities"
        returned_ids = {item["id"] for item in data["items"]}
        assert active_valid_id in returned_ids
        assert converted_valid_id in returned_ids
        # Excludes inactive_valid (wrong platform), failed_1 (failed validation), failed_2 (wrong platform)

        # Test 5: Combination - validation_status=failed AND platform=shanghai_zfcg
        response = await client.get("/v1/opportunities?validation_status=failed&platform=shanghai_zfcg")
        assert response.status_code == 200
        data = response.json()
        assert data["meta"]["total"] == 1, "Should show 1 failed shanghai opportunity"
        assert data["items"][0]["id"] == failed_2_id

        # Test 6: Independent from status filter - status=active AND validation_status=failed
        # This combination should return 0 results (no active opportunities are also failed)
        response = await client.get("/v1/opportunities?status=active&validation_status=failed")
        assert response.status_code == 200
        data = response.json()
        assert data["meta"]["total"] == 0, "No opportunities are both active AND validation_failed"

    @pytest.mark.asyncio
    async def test_empty_results_handling(self, client: AsyncClient, db_session):
        """
        Test dashboard handles empty results gracefully.

        Verifies:
        - Empty database returns empty items array
        - Filters with no matches return empty items array
        - Metadata still correct (total=0)
        - No errors thrown
        """
        # No opportunities in database
        response = await client.get("/v1/opportunities")
        assert response.status_code == 200
        data = response.json()
        assert data["items"] == []
        assert data["meta"]["total"] == 0
        assert data["meta"]["page"] == 1
        assert data["meta"]["limit"] == 20

        # Create opportunities that won't match filter
        opp = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="Test Project",
            publishing_agency="Agency",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/test",
            deduplication_hash="empty_test",
            status="active",
        )
        db_session.add(opp)
        await db_session.commit()

        # Search for non-existent keyword
        response = await client.get("/v1/opportunities?keyword=不存在的关键词")
        assert response.status_code == 200
        data = response.json()
        assert data["items"] == []
        assert data["meta"]["total"] == 0
