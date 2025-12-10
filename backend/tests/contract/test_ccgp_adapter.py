"""Contract test for CCGP (中国政府采购网) platform adapter.

This test defines the expected interface and behavior that the CCGP adapter
MUST implement. Following TDD, this test is written FIRST and MUST FAIL
before implementation begins.

Test Scope (per FR-001, FR-002, FR-006):
- Fetch opportunities from CCGP platform
- Parse opportunity details with required fields
- Handle missing/malformed data gracefully
- Deduplicate via composite hash (md5 of notice_id + platform)
- Return standardized opportunity objects

Platform Details (per ccgp_central.md playbook):
- Source: ccgp_central
- Frequency: 30-minute intervals
- Fields: noticeId, title, publishTime, budget, deadline, procurer, attachments
- Deduplication: Notice ID + source platform composite key
"""
import pytest
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Dict, Any


class TestCCGPAdapterContract:
    """Contract tests for CCGP platform adapter interface."""

    @pytest.mark.asyncio
    async def test_adapter_implements_required_methods(self):
        """Adapter MUST implement fetch, parse, and validate methods."""
        # Import will fail until adapter is implemented (RED phase)
        from src.services.aggregation.ccgp_adapter import CCGPAdapter

        adapter = CCGPAdapter()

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
        from src.services.aggregation.ccgp_adapter import CCGPAdapter

        adapter = CCGPAdapter()

        # Fetch opportunities from last 7 days (per playbook default)
        raw_opportunities = await adapter.fetch(days=7, max_results=10)

        # Verify return type
        assert isinstance(raw_opportunities, list), "fetch() must return a list"

        # If opportunities found, verify structure
        if raw_opportunities:
            opportunity = raw_opportunities[0]
            assert isinstance(opportunity, dict), "Each opportunity must be a dictionary"

            # Required fields per ccgp_central.md playbook
            required_fields = [
                "noticeId",  # 公告编号 (primary key component)
                "title",  # 项目名称
                "publishTime",  # 发布时间
            ]

            for field in required_fields:
                assert field in opportunity, f"Missing required field: {field}"

    @pytest.mark.asyncio
    async def test_parse_converts_to_standardized_opportunity_schema(self):
        """parse() MUST convert platform-specific data to standardized schema."""
        from src.services.aggregation.ccgp_adapter import CCGPAdapter

        adapter = CCGPAdapter()

        # Sample raw data from CCGP platform
        raw_data = {
            "noticeId": "CCGP-20241015-123456",
            "title": "某市政府办公软件采购项目",
            "publishTime": "2024-10-15 10:30:00",
            "budget": "50-80万元",
            "deadline": "2024-11-15 16:00:00",
            "procurer": "某市财政局",
            "attachments": [
                {
                    "name": "招标文件.pdf",
                    "url": "https://www.ccgp.gov.cn/files/123456.pdf",
                    "hash": "sha256:abc123...",
                }
            ],
            "url": "https://www.ccgp.gov.cn/notice/123456",
        }

        parsed = adapter.parse(raw_data)

        # Verify standardized schema (per opportunity model in schema.sql)
        assert isinstance(parsed, dict), "Parsed opportunity must be a dictionary"

        # Required standardized fields
        assert parsed["source_platform"] == "ccgp_central"
        assert parsed["tender_title"] == "某市政府办公软件采购项目"
        assert parsed["publishing_agency"] == "某市财政局"
        assert parsed["opportunity_url"] == "https://www.ccgp.gov.cn/notice/123456"

        # Budget parsing (convert range text to numeric min/max)
        assert "budget_min" in parsed
        assert "budget_max" in parsed
        assert isinstance(parsed["budget_min"], (int, float, Decimal))
        assert parsed["budget_currency"] == "CNY"

        # Date parsing (convert to ISO 8601 datetime)
        assert "publication_date" in parsed
        assert "deadline" in parsed
        assert isinstance(parsed["publication_date"], (str, datetime))
        assert isinstance(parsed["deadline"], (str, datetime))

        # Attachments preservation
        assert "attachments" in parsed
        assert isinstance(parsed["attachments"], list)

    @pytest.mark.asyncio
    async def test_parse_handles_missing_optional_fields_gracefully(self):
        """parse() MUST handle missing optional fields without crashing."""
        from src.services.aggregation.ccgp_adapter import CCGPAdapter

        adapter = CCGPAdapter()

        # Minimal required fields only (FR-006: handle incomplete data)
        raw_data = {
            "noticeId": "CCGP-20241015-789012",
            "title": "项目标题",
            "publishTime": "2024-10-15 10:00:00",
            # Missing: budget, deadline, procurer, attachments
        }

        parsed = adapter.parse(raw_data)

        # Should not crash, fill with None/defaults
        assert parsed["source_platform"] == "ccgp_central"
        assert parsed["tender_title"] == "项目标题"
        assert parsed["budget_min"] is None or parsed["budget_min"] == 0
        assert parsed["deadline"] is None

    @pytest.mark.asyncio
    async def test_validate_rejects_invalid_opportunities(self):
        """validate() MUST reject opportunities with invalid/missing required fields."""
        from src.services.aggregation.ccgp_adapter import CCGPAdapter

        adapter = CCGPAdapter()

        # Missing required fields
        invalid_opportunity = {
            "source_platform": "ccgp_central",
            # Missing: tender_title, publication_date
        }

        is_valid, errors = adapter.validate(invalid_opportunity)

        assert is_valid is False, "validate() must return False for invalid data"
        assert isinstance(errors, list), "validate() must return list of error messages"
        assert len(errors) > 0, "validate() must provide error details"

    @pytest.mark.asyncio
    async def test_validate_accepts_complete_opportunities(self):
        """validate() MUST accept opportunities with all required fields."""
        from src.services.aggregation.ccgp_adapter import CCGPAdapter

        adapter = CCGPAdapter()

        # Complete valid opportunity
        valid_opportunity = {
            "source_platform": "ccgp_central",
            "tender_title": "某市政府办公软件采购项目",
            "publishing_agency": "某市财政局",
            "budget_min": Decimal("500000.00"),
            "budget_max": Decimal("800000.00"),
            "budget_currency": "CNY",
            "publication_date": datetime(2024, 10, 15, 10, 0, 0, tzinfo=timezone.utc),
            "deadline": datetime(2024, 11, 15, 16, 0, 0, tzinfo=timezone.utc),
            "opportunity_url": "https://www.ccgp.gov.cn/notice/123456",
        }

        is_valid, errors = adapter.validate(valid_opportunity)

        assert is_valid is True, f"validate() must accept valid data. Errors: {errors}"
        assert len(errors) == 0, "validate() must return empty error list for valid data"

    @pytest.mark.asyncio
    async def test_generate_dedup_hash_for_composite_key(self):
        """Adapter MUST generate md5 composite hash for deduplication (FR-002)."""
        from src.services.aggregation.ccgp_adapter import CCGPAdapter

        adapter = CCGPAdapter()

        opportunity = {
            "source_platform": "ccgp_central",
            "notice_id": "CCGP-20241015-123456",
        }

        dedup_hash = adapter.generate_dedup_hash(opportunity)

        # Verify hash format (32-character MD5 hex string)
        assert isinstance(dedup_hash, str), "Dedup hash must be a string"
        assert len(dedup_hash) == 32, "Dedup hash must be 32-character MD5 hex"
        assert dedup_hash.isalnum(), "Dedup hash must be alphanumeric"

        # Verify deterministic (same input → same hash)
        duplicate_hash = adapter.generate_dedup_hash(opportunity)
        assert dedup_hash == duplicate_hash, "Dedup hash must be deterministic"

    @pytest.mark.asyncio
    async def test_rate_limiting_compliance(self):
        """Adapter MUST respect rate limits (FR-028: 30-minute intervals)."""
        from src.services.aggregation.ccgp_adapter import CCGPAdapter

        adapter = CCGPAdapter()

        # Verify adapter has rate limit configuration
        assert hasattr(adapter, "rate_limit_seconds"), "Adapter must define rate_limit_seconds"
        assert adapter.rate_limit_seconds >= 1800, "Rate limit must be ≥30 minutes (1800s)"

    @pytest.mark.asyncio
    async def test_error_handling_for_network_failures(self):
        """Adapter MUST handle network failures gracefully (FR-037)."""
        from src.services.aggregation.ccgp_adapter import CCGPAdapter

        adapter = CCGPAdapter()

        # Simulate network failure (implementation will mock this)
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
        from src.services.aggregation.ccgp_adapter import CCGPAdapter

        adapter = CCGPAdapter()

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
