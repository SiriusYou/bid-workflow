"""Contract tests for Opportunity Search functionality.

User Story 5: View Opportunity Dashboard (Priority: P2)

Contract test coverage (per T079):
- GET /v1/opportunities?keyword=... - Full-text search with Chinese support
- GET /v1/opportunities?platform=... - Platform filter
- GET /v1/opportunities?status=... - Status filter
- GET /v1/opportunities?budget_min=...&budget_max=... - Budget range filter
- GET /v1/opportunities?date_from=...&date_to=... - Date range filter
- Combined multi-filter queries (FR-020)

Following TDD: These tests MUST FAIL before implementation.
"""
import pytest
from datetime import datetime, timezone, timedelta
from uuid import uuid4

from httpx import AsyncClient


class TestOpportunitySearch:
    """Contract tests for opportunity search and filtering."""

    @pytest.mark.asyncio
    async def test_search_by_keyword_chinese(self, client: AsyncClient, db_session):
        """Test GET /v1/opportunities?keyword=... with Chinese full-text search.

        Contract expectations (FR-019):
        - Chinese keyword matching using PostgreSQL GIN index
        - Case-insensitive search
        - Matches in tender_title and publishing_agency
        - Results ordered by relevance (match_score DESC) then publication_date DESC
        """
        from src.models.opportunity import Opportunity

        # Create test opportunities with varying Chinese content
        matching_opp1 = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="上海市云计算基础设施采购项目",  # Contains "云计算"
            publishing_agency="上海市政府采购中心",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/opp1",
            deduplication_hash="search_hash1",
            status="active",
        )

        matching_opp2 = Opportunity(
            id=uuid4(),
            source_platform="shanghai_zfcg",
            tender_title="大数据平台建设",  # Different content
            publishing_agency="云计算研究院",  # Contains "云计算"
            publication_date=datetime.now(timezone.utc) - timedelta(days=1),
            opportunity_url="https://test.com/opp2",
            deduplication_hash="search_hash2",
            status="active",
        )

        non_matching_opp = Opportunity(
            id=uuid4(),
            source_platform="guangdong_zfcg",
            tender_title="办公设备采购",  # No match
            publishing_agency="广东省采购中心",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/opp3",
            deduplication_hash="search_hash3",
            status="active",
        )

        db_session.add_all([matching_opp1, matching_opp2, non_matching_opp])
        await db_session.commit()

        # Search for "云计算"
        response = await client.get("/v1/opportunities?keyword=云计算")
        assert response.status_code == 200

        data = response.json()
        assert len(data["items"]) == 2

        # Verify correct opportunities returned
        returned_ids = {item["id"] for item in data["items"]}
        assert str(matching_opp1.id) in returned_ids
        assert str(matching_opp2.id) in returned_ids
        assert str(non_matching_opp.id) not in returned_ids

    @pytest.mark.asyncio
    async def test_filter_by_platform(self, client: AsyncClient, db_session):
        """Test GET /v1/opportunities?platform=... filters by source platform.

        Contract expectations (FR-020):
        - Platform filter accepts single platform value
        - Valid platforms: ccgp_central, shanghai_zfcg, guangdong_zfcg, beijing_ggzy
        - Returns only opportunities from specified platform
        """
        from src.models.opportunity import Opportunity

        shanghai_opp = Opportunity(
            id=uuid4(),
            source_platform="shanghai_zfcg",
            tender_title="上海项目",
            publishing_agency="上海机构",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/sh1",
            deduplication_hash="platform_hash1",
            status="active",
        )

        ccgp_opp = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="中央项目",
            publishing_agency="中央机构",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/ccgp1",
            deduplication_hash="platform_hash2",
            status="active",
        )

        db_session.add_all([shanghai_opp, ccgp_opp])
        await db_session.commit()

        # Filter by shanghai_zfcg
        response = await client.get("/v1/opportunities?platform=shanghai_zfcg")
        assert response.status_code == 200

        data = response.json()
        assert len(data["items"]) == 1
        assert data["items"][0]["source_platform"] == "shanghai_zfcg"

    @pytest.mark.asyncio
    async def test_filter_by_status(self, client: AsyncClient, db_session):
        """Test GET /v1/opportunities?status=... filters by opportunity status.

        Contract expectations (FR-020):
        - Status filter accepts: active, inactive, converted, validation_failed
        - Returns only opportunities with matching status
        """
        from src.models.opportunity import Opportunity

        active_opp = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="Active Opportunity",
            publishing_agency="Agency",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/active",
            deduplication_hash="status_hash1",
            status="active",
        )

        failed_opp = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="Failed Opportunity",
            publishing_agency="Agency",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/failed",
            deduplication_hash="status_hash2",
            status="validation_failed",
            validation_errors=["missing_deadline"],
        )

        db_session.add_all([active_opp, failed_opp])
        await db_session.commit()

        # Filter by validation_failed
        response = await client.get("/v1/opportunities?status=validation_failed")
        assert response.status_code == 200

        data = response.json()
        assert len(data["items"]) == 1
        assert data["items"][0]["status"] == "validation_failed"

    @pytest.mark.asyncio
    async def test_filter_by_budget_range(self, client: AsyncClient, db_session):
        """Test GET /v1/opportunities?budget_min=...&budget_max=... filters by budget.

        Contract expectations (FR-020):
        - Budget filters accept numeric values
        - Returns opportunities where budget range overlaps filter range
        - Opportunities without budget (NULL) are excluded
        """
        from src.models.opportunity import Opportunity

        high_budget_opp = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="High Budget Project",
            publishing_agency="Agency",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/high",
            deduplication_hash="budget_hash1",
            budget_min=2000000.0,
            budget_max=5000000.0,
            status="active",
        )

        low_budget_opp = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="Low Budget Project",
            publishing_agency="Agency",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/low",
            deduplication_hash="budget_hash2",
            budget_min=100000.0,
            budget_max=500000.0,
            status="active",
        )

        no_budget_opp = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="No Budget Project",
            publishing_agency="Agency",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/nobudget",
            deduplication_hash="budget_hash3",
            budget_min=None,
            budget_max=None,
            status="active",
        )

        db_session.add_all([high_budget_opp, low_budget_opp, no_budget_opp])
        await db_session.commit()

        # Filter: budget_min=500K, budget_max=3M (should match high_budget_opp only)
        response = await client.get("/v1/opportunities?budget_min=500000&budget_max=3000000")
        assert response.status_code == 200

        data = response.json()
        assert len(data["items"]) == 1
        assert data["items"][0]["id"] == str(high_budget_opp.id)

    @pytest.mark.asyncio
    async def test_filter_by_date_range(self, client: AsyncClient, db_session):
        """Test GET /v1/opportunities?date_from=...&date_to=... filters by publication date.

        Contract expectations (FR-020):
        - Date filters accept ISO 8601 format
        - Returns opportunities published within date range (inclusive)
        """
        from src.models.opportunity import Opportunity

        today = datetime.now(timezone.utc).date()
        yesterday = today - timedelta(days=1)
        week_ago = today - timedelta(days=7)

        recent_opp = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="Recent Project",
            publishing_agency="Agency",
            publication_date=datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc),
            opportunity_url="https://test.com/recent",
            deduplication_hash="date_hash1",
            status="active",
        )

        old_opp = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="Old Project",
            publishing_agency="Agency",
            publication_date=datetime.combine(week_ago, datetime.min.time(), tzinfo=timezone.utc),
            opportunity_url="https://test.com/old",
            deduplication_hash="date_hash2",
            status="active",
        )

        db_session.add_all([recent_opp, old_opp])
        await db_session.commit()

        # Filter: last 3 days
        date_from = (today - timedelta(days=2)).isoformat()
        date_to = today.isoformat()

        response = await client.get(f"/v1/opportunities?date_from={date_from}&date_to={date_to}")
        assert response.status_code == 200

        data = response.json()
        assert len(data["items"]) == 1
        assert data["items"][0]["id"] == str(recent_opp.id)

    @pytest.mark.asyncio
    async def test_combined_filters(self, client: AsyncClient, db_session):
        """Test GET /v1/opportunities with multiple filters (FR-020 multi-filter support).

        Contract expectations:
        - All filters applied with AND logic
        - Correct subset returned
        """
        from src.models.opportunity import Opportunity

        matching_opp = Opportunity(
            id=uuid4(),
            source_platform="shanghai_zfcg",
            tender_title="上海云计算项目",  # Contains "云计算"
            publishing_agency="上海机构",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/match",
            deduplication_hash="combined_hash1",
            budget_min=800000.0,
            budget_max=2000000.0,
            status="active",
        )

        non_matching_platform = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",  # Wrong platform
            tender_title="云计算项目",
            publishing_agency="机构",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/nomatch1",
            deduplication_hash="combined_hash2",
            budget_min=1000000.0,
            budget_max=2000000.0,
            status="active",
        )

        non_matching_budget = Opportunity(
            id=uuid4(),
            source_platform="shanghai_zfcg",
            tender_title="云计算项目",
            publishing_agency="机构",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/nomatch2",
            deduplication_hash="combined_hash3",
            budget_min=100000.0,  # Budget too low
            budget_max=300000.0,
            status="active",
        )

        db_session.add_all([matching_opp, non_matching_platform, non_matching_budget])
        await db_session.commit()

        # Combined filters: keyword + platform + budget_min
        response = await client.get(
            "/v1/opportunities?keyword=云计算&platform=shanghai_zfcg&budget_min=500000"
        )
        assert response.status_code == 200

        data = response.json()
        assert len(data["items"]) == 1
        assert data["items"][0]["id"] == str(matching_opp.id)

    @pytest.mark.asyncio
    async def test_search_with_pagination(self, client: AsyncClient, db_session):
        """Test search results respect pagination parameters.

        Contract expectations:
        - Filtered results paginated correctly
        - Metadata reflects filtered total count
        """
        from src.models.opportunity import Opportunity

        # Create 15 shanghai opportunities
        for i in range(15):
            opp = Opportunity(
                id=uuid4(),
                source_platform="shanghai_zfcg",
                tender_title=f"上海项目 {i+1}",
                publishing_agency="上海机构",
                publication_date=datetime.now(timezone.utc),
                opportunity_url=f"https://test.com/sh{i}",
                deduplication_hash=f"page_hash{i}",
                status="active",
            )
            db_session.add(opp)

        # Create 5 beijing opportunities (filtered out)
        for i in range(5):
            opp = Opportunity(
                id=uuid4(),
                source_platform="beijing_ggzy",
                tender_title=f"北京项目 {i+1}",
                publishing_agency="北京机构",
                publication_date=datetime.now(timezone.utc),
                opportunity_url=f"https://test.com/bj{i}",
                deduplication_hash=f"page_bj_hash{i}",
                status="active",
            )
            db_session.add(opp)

        await db_session.commit()

        # Filter by shanghai with pagination
        response = await client.get("/v1/opportunities?platform=shanghai_zfcg&page=1&limit=10")
        assert response.status_code == 200

        data = response.json()
        assert len(data["items"]) == 10
        assert data["meta"]["total"] == 15  # Filtered total, not global total
        assert data["meta"]["page"] == 1

        # Page 2
        response = await client.get("/v1/opportunities?platform=shanghai_zfcg&page=2&limit=10")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 5
        assert data["meta"]["total"] == 15

    @pytest.mark.asyncio
    async def test_invalid_filter_values(self, client: AsyncClient):
        """Test search with invalid filter values returns appropriate errors.

        Contract expectations:
        - Invalid platform returns 422
        - Invalid status returns 422
        - Invalid date format returns 422
        - Clear error messages
        """
        # Invalid platform
        response = await client.get("/v1/opportunities?platform=invalid_platform")
        assert response.status_code == 422

        # Invalid status
        response = await client.get("/v1/opportunities?status=invalid_status")
        assert response.status_code == 422

        # Invalid date format
        response = await client.get("/v1/opportunities?date_from=not-a-date")
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_filter_by_validation_status(self, client: AsyncClient, db_session):
        """Test GET /v1/opportunities?validation_status=... filters by validation success/failure.

        Contract expectations (T090b: FR-031):
        - validation_status filter accepts: 'valid', 'failed'
        - validation_status=valid returns opportunities where status != validation_failed
        - validation_status=failed returns opportunities where status = validation_failed
        - Independent from status filter (can combine both)
        - Invalid values return 422
        """
        from src.models.opportunity import Opportunity

        # Create opportunities with different validation states
        active_valid = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="Active Valid Opportunity",
            publishing_agency="Agency",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/active_valid",
            deduplication_hash="val_status_hash1",
            status="active",  # Valid (not validation_failed)
            validation_errors=None,
        )

        inactive_valid = Opportunity(
            id=uuid4(),
            source_platform="shanghai_zfcg",
            tender_title="Inactive Valid Opportunity",
            publishing_agency="Agency",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/inactive_valid",
            deduplication_hash="val_status_hash2",
            status="inactive",  # Valid (not validation_failed)
            validation_errors=None,
        )

        failed_opp = Opportunity(
            id=uuid4(),
            source_platform="ccgp_central",
            tender_title="Failed Opportunity",
            publishing_agency="Agency",
            publication_date=datetime.now(timezone.utc),
            opportunity_url="https://test.com/failed",
            deduplication_hash="val_status_hash3",
            status="validation_failed",  # Failed validation
            validation_errors=["missing_deadline"],
        )

        db_session.add_all([active_valid, inactive_valid, failed_opp])

        # Extract IDs before commit to avoid greenlet errors
        active_valid_id = str(active_valid.id)
        inactive_valid_id = str(inactive_valid.id)
        failed_opp_id = str(failed_opp.id)

        await db_session.commit()

        # Test 1: validation_status=valid (excludes validation_failed)
        response = await client.get("/v1/opportunities?validation_status=valid")
        assert response.status_code == 200

        data = response.json()
        assert len(data["items"]) == 2, "Should return 2 valid opportunities"
        returned_ids = {item["id"] for item in data["items"]}
        assert active_valid_id in returned_ids
        assert inactive_valid_id in returned_ids
        assert failed_opp_id not in returned_ids

        # Test 2: validation_status=failed (only validation_failed)
        response = await client.get("/v1/opportunities?validation_status=failed")
        assert response.status_code == 200

        data = response.json()
        assert len(data["items"]) == 1, "Should return 1 failed opportunity"
        assert data["items"][0]["id"] == failed_opp_id
        assert data["items"][0]["status"] == "validation_failed"

        # Test 3: Combination - validation_status=valid AND platform=ccgp_central
        response = await client.get(
            "/v1/opportunities?validation_status=valid&platform=ccgp_central"
        )
        assert response.status_code == 200

        data = response.json()
        assert len(data["items"]) == 1, "Should return 1 valid ccgp_central opportunity"
        assert data["items"][0]["id"] == active_valid_id

        # Test 4: Independence from status filter - status=active AND validation_status=failed
        # This should return 0 results since no opportunity can be both active AND validation_failed
        response = await client.get(
            "/v1/opportunities?status=active&validation_status=failed"
        )
        assert response.status_code == 200

        data = response.json()
        assert len(data["items"]) == 0, "No opportunities are both active AND validation_failed"

        # Test 5: Invalid validation_status value
        response = await client.get("/v1/opportunities?validation_status=invalid")
        assert response.status_code == 422, "Invalid validation_status should return 422"
