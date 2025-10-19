"""Contract test for Guangdong ZFCG (广东省政府采购/公共资源) platform adapter.

This test defines the expected interface and behavior that the Guangdong adapter
MUST implement. Following TDD, this test is written FIRST and MUST FAIL
before implementation begins.

Test Scope (per FR-001, FR-002, FR-006):
- Fetch opportunities from Guangdong ZFCG/Public Resources platform
- Parse opportunity details with required fields
- Handle missing/malformed data gracefully
- Deduplicate via composite hash (md5 of notice_id + platform)
- Return standardized opportunity objects

Platform Details (per guangdong_zfcg.md playbook):
- Source: guangdong_zfcg
- Frequency: 30-minute intervals
- Fields: bidId, projectName, publishTime, budget, deadline, procurer
- Special handling: May require CA certificate verification
- Deduplication: Project ID + source platform composite key
"""
import pytest
from datetime import datetime, timezone
from decimal import Decimal


class TestGuangdongAdapterContract:
    """Contract tests for Guangdong ZFCG platform adapter interface."""

    @pytest.mark.asyncio
    async def test_adapter_implements_required_methods(self):
        """Adapter MUST implement fetch, parse, and validate methods."""
        from src.services.aggregation.guangdong_adapter import GuangdongAdapter

        adapter = GuangdongAdapter()

        # Verify required methods exist
        assert hasattr(adapter, "fetch"), "Adapter must implement fetch() method"
        assert hasattr(adapter, "parse"), "Adapter must implement parse() method"
        assert hasattr(adapter, "validate"), "Adapter must implement validate() method"

        # Verify methods are callable
        assert callable(adapter.fetch)
        assert callable(adapter.parse)
        assert callable(adapter.validate)

    @pytest.mark.asyncio
    async def test_fetch_returns_raw_data_with_required_structure(self):
        """fetch() MUST return list of dictionaries with platform-specific fields."""
        from src.services.aggregation.guangdong_adapter import GuangdongAdapter

        adapter = GuangdongAdapter()

        # Fetch opportunities from last 7 days
        raw_opportunities = await adapter.fetch(days=7, max_results=10)

        # Verify return type
        assert isinstance(raw_opportunities, list), "fetch() must return a list"

        # If opportunities found, verify structure
        if raw_opportunities:
            opportunity = raw_opportunities[0]
            assert isinstance(opportunity, dict), "Each opportunity must be a dictionary"

            # Required fields per guangdong_zfcg.md playbook
            required_fields = [
                "bidId",  # 项目编号 (primary key component)
                "projectName",  # 项目名称
                "publishTime",  # 发布时间
            ]

            for field in required_fields:
                assert field in opportunity, f"Missing required field: {field}"

    @pytest.mark.asyncio
    async def test_parse_converts_to_standardized_opportunity_schema(self):
        """parse() MUST convert platform-specific data to standardized schema."""
        from src.services.aggregation.guangdong_adapter import GuangdongAdapter

        adapter = GuangdongAdapter()

        # Sample raw data from Guangdong ZFCG platform
        raw_data = {
            "bidId": "GD-GGZYJY-20241015-888",
            "projectName": "广东省某市教育信息化设备采购",
            "publishTime": "2024-10-15 09:00:00",
            "budget": "300万元",
            "deadline": "2024-11-25 15:00:00",
            "procurer": "广东省某市教育局",
            "url": "https://gdggzy.gov.cn/project/GD-GGZYJY-20241015-888",
            "region": "广东省",
            "useCA": True,  # Platform may require CA certificate
        }

        parsed = adapter.parse(raw_data)

        # Verify standardized schema
        assert isinstance(parsed, dict), "Parsed opportunity must be a dictionary"

        # Required standardized fields
        assert parsed["source_platform"] == "guangdong_zfcg"
        assert parsed["tender_title"] == "广东省某市教育信息化设备采购"
        assert parsed["publishing_agency"] == "广东省某市教育局"
        assert parsed["opportunity_url"] == "https://gdggzy.gov.cn/project/GD-GGZYJY-20241015-888"

        # Budget parsing
        assert "budget_min" in parsed
        assert "budget_max" in parsed
        assert isinstance(parsed["budget_min"], (int, float, Decimal))
        assert parsed["budget_currency"] == "CNY"

        # Date parsing
        assert "publication_date" in parsed
        assert "deadline" in parsed
        assert isinstance(parsed["publication_date"], (str, datetime))
        assert isinstance(parsed["deadline"], (str, datetime))

        # Region parsing
        assert "region" in parsed
        assert parsed["region"] == "广东省"

    @pytest.mark.asyncio
    async def test_parse_handles_missing_optional_fields_gracefully(self):
        """parse() MUST handle missing optional fields without crashing."""
        from src.services.aggregation.guangdong_adapter import GuangdongAdapter

        adapter = GuangdongAdapter()

        # Minimal required fields only
        raw_data = {
            "bidId": "GD-GGZYJY-20241015-999",
            "projectName": "项目标题",
            "publishTime": "2024-10-15 10:00:00",
            # Missing: budget, deadline, procurer, region, useCA
        }

        parsed = adapter.parse(raw_data)

        # Should not crash, fill with None/defaults
        assert parsed["source_platform"] == "guangdong_zfcg"
        assert parsed["tender_title"] == "项目标题"
        assert parsed["budget_min"] is None or parsed["budget_min"] == 0
        assert parsed["deadline"] is None

    @pytest.mark.asyncio
    async def test_validate_rejects_invalid_opportunities(self):
        """validate() MUST reject opportunities with invalid/missing required fields."""
        from src.services.aggregation.guangdong_adapter import GuangdongAdapter

        adapter = GuangdongAdapter()

        # Missing required fields
        invalid_opportunity = {
            "source_platform": "guangdong_zfcg",
            # Missing: tender_title, publication_date
        }

        is_valid, errors = adapter.validate(invalid_opportunity)

        assert is_valid is False, "validate() must return False for invalid data"
        assert isinstance(errors, list), "validate() must return list of error messages"
        assert len(errors) > 0, "validate() must provide error details"

    @pytest.mark.asyncio
    async def test_validate_accepts_complete_opportunities(self):
        """validate() MUST accept opportunities with all required fields."""
        from src.services.aggregation.guangdong_adapter import GuangdongAdapter

        adapter = GuangdongAdapter()

        # Complete valid opportunity
        valid_opportunity = {
            "source_platform": "guangdong_zfcg",
            "tender_title": "广东省某市教育信息化设备采购",
            "publishing_agency": "广东省某市教育局",
            "budget_min": Decimal("3000000.00"),
            "budget_max": Decimal("3000000.00"),
            "budget_currency": "CNY",
            "publication_date": datetime(2024, 10, 15, 9, 0, 0, tzinfo=timezone.utc),
            "deadline": datetime(2024, 11, 25, 15, 0, 0, tzinfo=timezone.utc),
            "opportunity_url": "https://gdggzy.gov.cn/project/GD-GGZYJY-20241015-888",
            "region": "广东省",
        }

        is_valid, errors = adapter.validate(valid_opportunity)

        assert is_valid is True, f"validate() must accept valid data. Errors: {errors}"
        assert len(errors) == 0, "validate() must return empty error list for valid data"

    @pytest.mark.asyncio
    async def test_generate_dedup_hash_for_composite_key(self):
        """Adapter MUST generate md5 composite hash for deduplication (FR-002)."""
        from src.services.aggregation.guangdong_adapter import GuangdongAdapter

        adapter = GuangdongAdapter()

        opportunity = {
            "source_platform": "guangdong_zfcg",
            "notice_id": "GD-GGZYJY-20241015-888",
        }

        dedup_hash = adapter.generate_dedup_hash(opportunity)

        # Verify hash format
        assert isinstance(dedup_hash, str), "Dedup hash must be a string"
        assert len(dedup_hash) == 32, "Dedup hash must be 32-character MD5 hex"
        assert dedup_hash.isalnum(), "Dedup hash must be alphanumeric"

        # Verify deterministic
        duplicate_hash = adapter.generate_dedup_hash(opportunity)
        assert dedup_hash == duplicate_hash, "Dedup hash must be deterministic"

    @pytest.mark.asyncio
    async def test_rate_limiting_compliance(self):
        """Adapter MUST respect rate limits (FR-028: 30-minute intervals)."""
        from src.services.aggregation.guangdong_adapter import GuangdongAdapter

        adapter = GuangdongAdapter()

        # Verify adapter has rate limit configuration
        assert hasattr(adapter, "rate_limit_seconds"), "Adapter must define rate_limit_seconds"
        assert adapter.rate_limit_seconds >= 1800, "Rate limit must be ≥30 minutes (1800s)"

    @pytest.mark.asyncio
    async def test_error_handling_for_network_failures(self):
        """Adapter MUST handle network failures gracefully (FR-037)."""
        from src.services.aggregation.guangdong_adapter import GuangdongAdapter

        adapter = GuangdongAdapter()

        # Adapter should not crash, should return empty list and log error
        try:
            opportunities = await adapter.fetch(days=1, max_results=5, _simulate_network_error=True)
            assert isinstance(opportunities, list), "Must return list even on network error"
            assert len(opportunities) == 0, "Must return empty list on network error"
        except Exception as e:
            pytest.fail(f"Adapter must not raise exceptions on network errors: {e}")

    @pytest.mark.asyncio
    async def test_platform_health_metrics_collection(self):
        """Adapter MUST collect health metrics (FR-029, FR-036)."""
        from src.services.aggregation.guangdong_adapter import GuangdongAdapter

        adapter = GuangdongAdapter()

        # After fetch operation, adapter should record health metrics
        await adapter.fetch(days=1, max_results=5)

        # Verify metrics are accessible
        metrics = adapter.get_health_metrics()

        assert isinstance(metrics, dict), "Health metrics must be a dictionary"
        assert "response_time_ms" in metrics, "Must track response time"
        assert "success_rate" in metrics, "Must track success rate"
        assert "last_check_time" in metrics, "Must track last check time"

        # Verify metric types
        assert isinstance(metrics["response_time_ms"], (int, float))
        assert 0 <= metrics["success_rate"] <= 1.0

    @pytest.mark.asyncio
    async def test_handles_regional_filtering(self):
        """Adapter MUST support regional filtering for Guangdong-specific opportunities."""
        from src.services.aggregation.guangdong_adapter import GuangdongAdapter

        adapter = GuangdongAdapter()

        # Fetch with regional filter
        opportunities = await adapter.fetch(days=7, region="广东省")

        # All results should be Guangdong-region
        for opp in opportunities:
            parsed = adapter.parse(opp)
            assert "region" in parsed
            assert "广东" in parsed["region"], "Regional filter must be respected"
