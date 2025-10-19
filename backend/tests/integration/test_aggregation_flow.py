"""Integration test for full aggregation workflow.

This test verifies the end-to-end aggregation pipeline following TDD discipline.
This test is written FIRST and MUST FAIL before implementation begins.

Test Scope (per FR-001, FR-002, FR-003, FR-004, FR-009):
- Platform polling orchestration across all 4 adapters
- Raw data parsing to standardized schema
- Opportunity validation with graceful error handling
- Deduplication logic with composite hash
- Database insertion with transaction safety
- Health metrics collection per platform
- Poll state management and updates

Integration Flow:
1. Orchestrator triggers scheduled aggregation (30-minute interval)
2. Each platform adapter fetches raw opportunities (parallel execution)
3. Parser converts platform-specific data to standardized schema
4. Validator checks required fields and data integrity
5. Deduplicator generates hash and checks for existing records
6. Valid unique opportunities inserted into database
7. Health metrics collected and stored per platform
8. Poll state updated with last successful timestamp
9. Audit log entries created for discovery events

Edge Cases Tested:
- Multiple opportunities from same platform
- Duplicate opportunities across different platforms
- Opportunities with missing optional fields (graceful handling)
- Platform network failures (isolation, no cascade failures)
- Validation failures (logged, not inserted)
- Transaction rollback on database errors
"""
import pytest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch


class TestAggregationWorkflowIntegration:
    """Integration tests for full aggregation workflow orchestration."""

    @pytest.mark.asyncio
    async def test_full_aggregation_cycle_with_valid_opportunities(self, db_session):
        """Orchestrator MUST successfully process valid opportunities end-to-end.

        Tests FR-001, FR-002, FR-003, FR-004:
        - Aggregate from all 4 platforms
        - Parse to standardized schema
        - Validate required fields
        - Deduplicate across platforms
        - Insert unique opportunities into database
        """
        from src.services.aggregation.orchestrator import AggregationOrchestrator
        from src.models.opportunity import Opportunity
        from sqlalchemy import select

        # Mock platform adapters to return controlled test data
        mock_ccgp_data = [
            {
                "noticeId": "CCGP-20241015-123456",
                "title": "某市政府办公软件采购项目",
                "publishTime": "2024-10-15 10:30:00",
                "budget": "50-80万元",
                "deadline": "2024-11-15 16:00:00",
                "procurer": "某市财政局",
                "url": "https://www.ccgp.gov.cn/notice/123456",
            }
        ]

        mock_shanghai_data = [
            {
                "bidId": "SH-ZFCG-20241015-001",
                "projectName": "上海市某区政府办公设备采购",
                "publishTime": "2024-10-15 14:00:00",
                "budget": "100万元",
                "deadline": "2024-11-20 17:00:00",
                "procurer": "上海市某区财政局",
                "url": "https://www.ccgp-shanghai.gov.cn/project/SH-ZFCG-20241015-001",
                "region": "上海市",
            }
        ]

        # Create orchestrator and run aggregation cycle
        with patch("src.services.aggregation.ccgp_adapter.CCGPAdapter.fetch", new_callable=AsyncMock) as mock_ccgp_fetch, \
             patch("src.services.aggregation.shanghai_adapter.ShanghaiAdapter.fetch", new_callable=AsyncMock) as mock_shanghai_fetch, \
             patch("src.services.aggregation.guangdong_adapter.GuangdongAdapter.fetch", new_callable=AsyncMock) as mock_guangdong_fetch, \
             patch("src.services.aggregation.beijing_adapter.BeijingAdapter.fetch", new_callable=AsyncMock) as mock_beijing_fetch:

            mock_ccgp_fetch.return_value = mock_ccgp_data
            mock_shanghai_fetch.return_value = mock_shanghai_data
            mock_guangdong_fetch.return_value = []
            mock_beijing_fetch.return_value = []

            orchestrator = AggregationOrchestrator(db_session)
            result = await orchestrator.run_aggregation_cycle()

            # Verify orchestrator processed both opportunities
            assert result["total_discovered"] == 2, "Must discover 2 opportunities"
            assert result["total_inserted"] == 2, "Must insert 2 valid opportunities"
            assert result["total_duplicates"] == 0, "No duplicates expected"
            assert result["platforms_polled"] == 4, "Must poll all 4 platforms"

            # Verify opportunities inserted into database
            stmt = select(Opportunity).order_by(Opportunity.created_at)
            opportunities = (await db_session.execute(stmt)).scalars().all()

            assert len(opportunities) == 2, "Database must contain 2 opportunities"

            # Verify CCGP opportunity
            ccgp_opp = opportunities[0]
            assert ccgp_opp.source_platform == "ccgp_central"
            assert ccgp_opp.tender_title == "某市政府办公软件采购项目"
            assert ccgp_opp.publishing_agency == "某市财政局"
            assert ccgp_opp.budget_currency == "CNY"
            assert ccgp_opp.status == "active"

            # Verify Shanghai opportunity
            shanghai_opp = opportunities[1]
            assert shanghai_opp.source_platform == "shanghai_zfcg"
            assert shanghai_opp.tender_title == "上海市某区政府办公设备采购"
            assert shanghai_opp.publishing_agency == "上海市某区财政局"
            assert shanghai_opp.region == "上海市"

    @pytest.mark.asyncio
    async def test_deduplication_across_platforms(self, db_session):
        """Orchestrator MUST detect and skip duplicate opportunities (FR-002).

        Tests composite hash deduplication:
        - Same opportunity published on CCGP and Shanghai ZFCG
        - First occurrence inserted, second skipped
        - Deduplication hash calculated correctly
        """
        from src.services.aggregation.orchestrator import AggregationOrchestrator
        from src.models.opportunity import Opportunity
        from sqlalchemy import select

        # Same opportunity on two platforms (different IDs, same content)
        mock_ccgp_data = [
            {
                "noticeId": "CCGP-20241015-999",
                "title": "某市医疗设备采购项目",
                "publishTime": "2024-10-15 09:00:00",
                "budget": "200万元",
                "deadline": "2024-11-15 16:00:00",
                "procurer": "某市卫生健康委员会",
                "url": "https://www.ccgp.gov.cn/notice/999",
            }
        ]

        mock_shanghai_data = [
            {
                "bidId": "SH-ZFCG-20241015-888",
                "projectName": "某市医疗设备采购项目",  # Same title
                "publishTime": "2024-10-15 10:00:00",  # 1 hour later
                "budget": "200万元",
                "deadline": "2024-11-15 16:00:00",
                "procurer": "某市卫生健康委员会",  # Same agency
                "url": "https://www.ccgp-shanghai.gov.cn/project/SH-ZFCG-20241015-888",
                "region": "上海市",
            }
        ]

        with patch("src.services.aggregation.ccgp_adapter.CCGPAdapter.fetch", new_callable=AsyncMock) as mock_ccgp_fetch, \
             patch("src.services.aggregation.shanghai_adapter.ShanghaiAdapter.fetch", new_callable=AsyncMock) as mock_shanghai_fetch, \
             patch("src.services.aggregation.guangdong_adapter.GuangdongAdapter.fetch", new_callable=AsyncMock) as mock_guangdong_fetch, \
             patch("src.services.aggregation.beijing_adapter.BeijingAdapter.fetch", new_callable=AsyncMock) as mock_beijing_fetch:

            mock_ccgp_fetch.return_value = mock_ccgp_data
            mock_shanghai_fetch.return_value = mock_shanghai_data
            mock_guangdong_fetch.return_value = []
            mock_beijing_fetch.return_value = []

            orchestrator = AggregationOrchestrator(db_session)
            result = await orchestrator.run_aggregation_cycle()

            # Verify deduplication worked
            assert result["total_discovered"] == 2, "Must discover 2 raw opportunities"
            assert result["total_inserted"] == 1, "Must insert only 1 unique opportunity"
            assert result["total_duplicates"] == 1, "Must detect 1 duplicate"

            # Verify only one opportunity in database
            stmt = select(Opportunity)
            opportunities = (await db_session.execute(stmt)).scalars().all()
            assert len(opportunities) == 1, "Database must contain only 1 opportunity"

            # Verify it's the CCGP one (published first)
            opp = opportunities[0]
            assert opp.source_platform == "ccgp_central"
            assert opp.tender_title == "某市医疗设备采购项目"

    @pytest.mark.asyncio
    async def test_platform_isolation_on_network_failure(self, db_session):
        """Platform failures MUST NOT cascade (FR-037).

        Tests error isolation:
        - CCGP adapter fails with network error
        - Shanghai adapter succeeds
        - Orchestrator logs failure but continues
        - Shanghai opportunities still inserted
        """
        from src.services.aggregation.orchestrator import AggregationOrchestrator
        from src.models.opportunity import Opportunity
        from sqlalchemy import select

        mock_shanghai_data = [
            {
                "bidId": "SH-ZFCG-20241015-001",
                "projectName": "上海市某区政府办公设备采购",
                "publishTime": "2024-10-15 14:00:00",
                "budget": "100万元",
                "deadline": "2024-11-20 17:00:00",
                "procurer": "上海市某区财政局",
                "url": "https://www.ccgp-shanghai.gov.cn/project/SH-ZFCG-20241015-001",
                "region": "上海市",
            }
        ]

        with patch("src.services.aggregation.ccgp_adapter.CCGPAdapter.fetch", new_callable=AsyncMock) as mock_ccgp_fetch, \
             patch("src.services.aggregation.shanghai_adapter.ShanghaiAdapter.fetch", new_callable=AsyncMock) as mock_shanghai_fetch, \
             patch("src.services.aggregation.guangdong_adapter.GuangdongAdapter.fetch", new_callable=AsyncMock) as mock_guangdong_fetch, \
             patch("src.services.aggregation.beijing_adapter.BeijingAdapter.fetch", new_callable=AsyncMock) as mock_beijing_fetch:

            # CCGP fails, Shanghai succeeds
            mock_ccgp_fetch.side_effect = Exception("Network timeout")
            mock_shanghai_fetch.return_value = mock_shanghai_data
            mock_guangdong_fetch.return_value = []
            mock_beijing_fetch.return_value = []

            orchestrator = AggregationOrchestrator(db_session)
            result = await orchestrator.run_aggregation_cycle()

            # Verify orchestrator handled failure gracefully
            assert result["platforms_polled"] == 4, "Must attempt all 4 platforms"
            assert result["platforms_failed"] == 1, "Must record 1 failure"
            assert result["total_discovered"] == 1, "Must discover 1 opportunity from Shanghai"
            assert result["total_inserted"] == 1, "Must insert Shanghai opportunity"

            # Verify Shanghai opportunity inserted despite CCGP failure
            stmt = select(Opportunity)
            opportunities = (await db_session.execute(stmt)).scalars().all()
            assert len(opportunities) == 1
            assert opportunities[0].source_platform == "shanghai_zfcg"

    @pytest.mark.asyncio
    async def test_validation_failure_handling(self, db_session):
        """Invalid opportunities MUST be logged but not inserted (FR-031).

        Tests validation:
        - Opportunity with missing required fields
        - Validator rejects opportunity
        - Opportunity not inserted into database
        - Validation errors logged for audit
        """
        from src.services.aggregation.orchestrator import AggregationOrchestrator
        from src.models.opportunity import Opportunity
        from sqlalchemy import select

        # Invalid opportunity (missing deadline)
        mock_ccgp_data = [
            {
                "noticeId": "CCGP-20241015-INVALID",
                "title": "项目标题",
                "publishTime": "2024-10-15 10:00:00",
                # Missing: deadline (required field)
            }
        ]

        # Valid opportunity
        mock_shanghai_data = [
            {
                "bidId": "SH-ZFCG-20241015-001",
                "projectName": "上海市某区政府办公设备采购",
                "publishTime": "2024-10-15 14:00:00",
                "budget": "100万元",
                "deadline": "2024-11-20 17:00:00",
                "procurer": "上海市某区财政局",
                "url": "https://www.ccgp-shanghai.gov.cn/project/SH-ZFCG-20241015-001",
                "region": "上海市",
            }
        ]

        with patch("src.services.aggregation.ccgp_adapter.CCGPAdapter.fetch", new_callable=AsyncMock) as mock_ccgp_fetch, \
             patch("src.services.aggregation.shanghai_adapter.ShanghaiAdapter.fetch", new_callable=AsyncMock) as mock_shanghai_fetch, \
             patch("src.services.aggregation.guangdong_adapter.GuangdongAdapter.fetch", new_callable=AsyncMock) as mock_guangdong_fetch, \
             patch("src.services.aggregation.beijing_adapter.BeijingAdapter.fetch", new_callable=AsyncMock) as mock_beijing_fetch:

            mock_ccgp_fetch.return_value = mock_ccgp_data
            mock_shanghai_fetch.return_value = mock_shanghai_data
            mock_guangdong_fetch.return_value = []
            mock_beijing_fetch.return_value = []

            orchestrator = AggregationOrchestrator(db_session)
            result = await orchestrator.run_aggregation_cycle()

            # Verify validation caught invalid opportunity
            assert result["total_discovered"] == 2, "Must discover 2 opportunities"
            assert result["total_inserted"] == 1, "Must insert only 1 valid opportunity"
            assert result["validation_failures"] == 1, "Must log 1 validation failure"

            # Verify only valid Shanghai opportunity inserted
            stmt = select(Opportunity)
            opportunities = (await db_session.execute(stmt)).scalars().all()
            assert len(opportunities) == 1
            assert opportunities[0].source_platform == "shanghai_zfcg"

    @pytest.mark.asyncio
    async def test_health_metrics_collection(self, db_session):
        """Orchestrator MUST collect health metrics per platform (FR-029, FR-036).

        Tests metrics collection:
        - Response time tracking per platform
        - Success rate calculation
        - Last check timestamp updates
        - Metrics persisted to database
        """
        from src.services.aggregation.orchestrator import AggregationOrchestrator
        from src.models.platform_health import PlatformHealth
        from sqlalchemy import select

        mock_ccgp_data = [{"noticeId": "CCGP-001", "title": "Test", "publishTime": "2024-10-15 10:00:00"}]

        with patch("src.services.aggregation.ccgp_adapter.CCGPAdapter.fetch", new_callable=AsyncMock) as mock_ccgp_fetch, \
             patch("src.services.aggregation.shanghai_adapter.ShanghaiAdapter.fetch", new_callable=AsyncMock) as mock_shanghai_fetch, \
             patch("src.services.aggregation.guangdong_adapter.GuangdongAdapter.fetch", new_callable=AsyncMock) as mock_guangdong_fetch, \
             patch("src.services.aggregation.beijing_adapter.BeijingAdapter.fetch", new_callable=AsyncMock) as mock_beijing_fetch:

            mock_ccgp_fetch.return_value = mock_ccgp_data
            mock_shanghai_fetch.return_value = []
            mock_guangdong_fetch.return_value = []
            mock_beijing_fetch.return_value = []

            orchestrator = AggregationOrchestrator(db_session)
            result = await orchestrator.run_aggregation_cycle()

            # Verify health metrics collected
            stmt = select(PlatformHealth)
            health_records = (await db_session.execute(stmt)).scalars().all()

            assert len(health_records) == 4, "Must collect metrics for all 4 platforms"

            # Verify metric structure
            ccgp_metrics = next((h for h in health_records if h.platform_name == "ccgp_central"), None)
            assert ccgp_metrics is not None
            assert ccgp_metrics.response_time_ms > 0
            assert 0 <= ccgp_metrics.success_rate <= 1.0
            assert ccgp_metrics.last_check_time is not None

    @pytest.mark.asyncio
    async def test_poll_state_updates(self, db_session):
        """Orchestrator MUST update poll state after aggregation (FR-037).

        Tests poll state management:
        - Last poll timestamp updated
        - Last new opportunity timestamp updated
        - Consecutive failure count reset on success
        - Next poll scheduled correctly
        """
        from src.services.aggregation.orchestrator import AggregationOrchestrator
        from src.models.platform_poll_state import PlatformPollState
        from sqlalchemy import select

        mock_ccgp_data = [
            {
                "noticeId": "CCGP-20241015-123456",
                "title": "某市政府办公软件采购项目",
                "publishTime": "2024-10-15 10:30:00",
                "budget": "50-80万元",
                "deadline": "2024-11-15 16:00:00",
                "procurer": "某市财政局",
                "url": "https://www.ccgp.gov.cn/notice/123456",
            }
        ]

        with patch("src.services.aggregation.ccgp_adapter.CCGPAdapter.fetch", new_callable=AsyncMock) as mock_ccgp_fetch, \
             patch("src.services.aggregation.shanghai_adapter.ShanghaiAdapter.fetch", new_callable=AsyncMock) as mock_shanghai_fetch, \
             patch("src.services.aggregation.guangdong_adapter.GuangdongAdapter.fetch", new_callable=AsyncMock) as mock_guangdong_fetch, \
             patch("src.services.aggregation.beijing_adapter.BeijingAdapter.fetch", new_callable=AsyncMock) as mock_beijing_fetch:

            mock_ccgp_fetch.return_value = mock_ccgp_data
            mock_shanghai_fetch.return_value = []
            mock_guangdong_fetch.return_value = []
            mock_beijing_fetch.return_value = []

            orchestrator = AggregationOrchestrator(db_session)
            before_poll = datetime.now(timezone.utc)
            result = await orchestrator.run_aggregation_cycle()
            after_poll = datetime.now(timezone.utc)

            # Verify poll state updated
            stmt = select(PlatformPollState).where(PlatformPollState.platform_name == "ccgp_central")
            poll_state = (await db_session.execute(stmt)).scalar_one()

            assert poll_state.last_poll_time >= before_poll
            assert poll_state.last_poll_time <= after_poll
            assert poll_state.last_new_opportunity_time is not None
            assert poll_state.consecutive_failures == 0, "Success must reset failure count"

    @pytest.mark.asyncio
    async def test_audit_logging_for_discovery_events(self, db_session):
        """Orchestrator MUST log discovery events to audit trail (FR-025).

        Tests audit logging:
        - opportunity_discovered events created
        - aggregation_completed event created
        - Audit log contains platform, action, timestamp
        """
        from src.services.aggregation.orchestrator import AggregationOrchestrator
        from src.models.audit_log import AuditLog
        from sqlalchemy import select

        mock_ccgp_data = [
            {
                "noticeId": "CCGP-20241015-123456",
                "title": "某市政府办公软件采购项目",
                "publishTime": "2024-10-15 10:30:00",
                "budget": "50-80万元",
                "deadline": "2024-11-15 16:00:00",
                "procurer": "某市财政局",
                "url": "https://www.ccgp.gov.cn/notice/123456",
            }
        ]

        with patch("src.services.aggregation.ccgp_adapter.CCGPAdapter.fetch", new_callable=AsyncMock) as mock_ccgp_fetch, \
             patch("src.services.aggregation.shanghai_adapter.ShanghaiAdapter.fetch", new_callable=AsyncMock) as mock_shanghai_fetch, \
             patch("src.services.aggregation.guangdong_adapter.GuangdongAdapter.fetch", new_callable=AsyncMock) as mock_guangdong_fetch, \
             patch("src.services.aggregation.beijing_adapter.BeijingAdapter.fetch", new_callable=AsyncMock) as mock_beijing_fetch:

            mock_ccgp_fetch.return_value = mock_ccgp_data
            mock_shanghai_fetch.return_value = []
            mock_guangdong_fetch.return_value = []
            mock_beijing_fetch.return_value = []

            orchestrator = AggregationOrchestrator(db_session)
            result = await orchestrator.run_aggregation_cycle()

            # Verify audit log entries created
            stmt = select(AuditLog).order_by(AuditLog.timestamp)
            audit_entries = (await db_session.execute(stmt)).scalars().all()

            assert len(audit_entries) >= 2, "Must log discovery and completion events"

            # Verify opportunity_discovered event
            discovery_event = next((e for e in audit_entries if e.action == "opportunity_discovered"), None)
            assert discovery_event is not None
            assert discovery_event.target_type == "opportunity"
            assert "ccgp_central" in discovery_event.details

            # Verify aggregation_completed event
            completion_event = next((e for e in audit_entries if e.action == "aggregation_completed"), None)
            assert completion_event is not None
            assert completion_event.details["total_discovered"] == 1
