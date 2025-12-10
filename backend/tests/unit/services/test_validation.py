"""Unit tests for validation service."""

import pytest
from datetime import datetime, timezone
from decimal import Decimal
from src.services.aggregation.validation import ValidationService


class TestSingleValidation:
    """Test validation of single opportunities."""

    def test_validate_valid_opportunity(self):
        """Should validate a complete, valid opportunity."""
        opp = {
            "source_platform": "ccgp_central",
            "tender_title": "医疗设备采购项目",
            "publishing_agency": "北京市卫生健康委员会",
            "budget_min": Decimal("500000.00"),
            "budget_max": Decimal("800000.00"),
            "publication_date": datetime(2025, 10, 15, tzinfo=timezone.utc),
            "deadline": datetime(2025, 11, 15, tzinfo=timezone.utc),
            "opportunity_url": "https://www.ccgp.gov.cn/notice/12345",
        }

        is_valid, errors = ValidationService.validate_single(opp)

        assert is_valid is True
        assert len(errors) == 0

    def test_validate_missing_platform(self):
        """Should reject opportunity with missing source_platform."""
        opp = {
            "tender_title": "项目名称",
            "publication_date": datetime(2025, 10, 15, tzinfo=timezone.utc),
            "opportunity_url": "https://example.com",
        }

        is_valid, errors = ValidationService.validate_single(opp)

        assert is_valid is False
        assert any("source_platform" in err for err in errors)

    def test_validate_empty_title(self):
        """Should reject opportunity with empty tender_title."""
        opp = {
            "source_platform": "ccgp_central",
            "tender_title": "   ",  # Only whitespace
            "publication_date": datetime(2025, 10, 15, tzinfo=timezone.utc),
            "opportunity_url": "https://example.com",
        }

        is_valid, errors = ValidationService.validate_single(opp)

        assert is_valid is False
        assert any("tender_title" in err for err in errors)

    def test_validate_missing_publication_date(self):
        """Should reject opportunity with missing publication_date."""
        opp = {
            "source_platform": "ccgp_central",
            "tender_title": "项目名称",
            "opportunity_url": "https://example.com",
        }

        is_valid, errors = ValidationService.validate_single(opp)

        assert is_valid is False
        assert any("publication_date" in err for err in errors)

    def test_validate_invalid_publication_date(self):
        """Should reject opportunity with non-datetime publication_date."""
        opp = {
            "source_platform": "ccgp_central",
            "tender_title": "项目名称",
            "publication_date": "2025-10-15",  # String instead of datetime
            "opportunity_url": "https://example.com",
        }

        is_valid, errors = ValidationService.validate_single(opp)

        assert is_valid is False
        assert any("publication_date" in err for err in errors)

    def test_validate_invalid_budget_range(self):
        """Should reject opportunity with budget_min > budget_max."""
        opp = {
            "source_platform": "ccgp_central",
            "tender_title": "项目名称",
            "publication_date": datetime(2025, 10, 15, tzinfo=timezone.utc),
            "opportunity_url": "https://example.com",
            "budget_min": Decimal("1000000.00"),
            "budget_max": Decimal("500000.00"),  # Max < Min
        }

        is_valid, errors = ValidationService.validate_single(opp)

        assert is_valid is False
        assert any("budget range" in err for err in errors)

    def test_validate_budget_min_only(self):
        """Should allow opportunity with only budget_min."""
        opp = {
            "source_platform": "ccgp_central",
            "tender_title": "项目名称",
            "publication_date": datetime(2025, 10, 15, tzinfo=timezone.utc),
            "deadline": datetime(2025, 11, 15, tzinfo=timezone.utc),
            "opportunity_url": "https://example.com",
            "budget_min": Decimal("500000.00"),
            "budget_max": None,
        }

        is_valid, errors = ValidationService.validate_single(opp)

        assert is_valid is True
        assert len(errors) == 0

    def test_validate_empty_url(self):
        """Should reject opportunity with empty opportunity_url."""
        opp = {
            "source_platform": "ccgp_central",
            "tender_title": "项目名称",
            "publication_date": datetime(2025, 10, 15, tzinfo=timezone.utc),
            "opportunity_url": "",  # Empty string
        }

        is_valid, errors = ValidationService.validate_single(opp)

        assert is_valid is False
        assert any("opportunity_url" in err for err in errors)

    def test_validate_multiple_errors(self):
        """Should report all validation errors."""
        opp = {
            # Missing source_platform
            "tender_title": "",  # Empty title
            # Missing publication_date
            # Missing opportunity_url
        }

        is_valid, errors = ValidationService.validate_single(opp)

        assert is_valid is False
        assert len(errors) >= 3  # At least 3 errors


class TestBatchValidation:
    """Test batch validation."""

    def test_validate_batch_all_valid(self):
        """Should validate batch with all valid opportunities."""
        opps = [
            {
                "source_platform": "ccgp_central",
                "tender_title": "Project A",
                "publication_date": datetime(2025, 10, 15, tzinfo=timezone.utc),
                "deadline": datetime(2025, 11, 15, tzinfo=timezone.utc),
                "opportunity_url": "https://example.com/a",
            },
            {
                "source_platform": "ccgp_central",
                "tender_title": "Project B",
                "publication_date": datetime(2025, 10, 16, tzinfo=timezone.utc),
                "deadline": datetime(2025, 11, 16, tzinfo=timezone.utc),
                "opportunity_url": "https://example.com/b",
            },
        ]

        valid, invalid = ValidationService.validate_batch(opps, strict=True)

        assert len(valid) == 2
        assert len(invalid) == 0

    def test_validate_batch_some_invalid(self):
        """Should separate valid and invalid opportunities."""
        opps = [
            {
                "source_platform": "ccgp_central",
                "tender_title": "Valid Project",
                "publication_date": datetime(2025, 10, 15, tzinfo=timezone.utc),
                "deadline": datetime(2025, 11, 15, tzinfo=timezone.utc),
                "opportunity_url": "https://example.com/valid",
            },
            {
                # Missing required fields
                "tender_title": "",
            },
        ]

        valid, invalid = ValidationService.validate_batch(opps, strict=True)

        assert len(valid) == 1
        assert len(invalid) == 1
        assert invalid[0][0]["tender_title"] == ""  # The invalid opportunity
        assert len(invalid[0][1]) > 0  # Has error messages

    def test_validate_batch_lenient_mode(self):
        """Should allow invalid opportunities in lenient mode."""
        opps = [
            {
                "source_platform": "ccgp_central",
                "tender_title": "Valid Project",
                "publication_date": datetime(2025, 10, 15, tzinfo=timezone.utc),
                "opportunity_url": "https://example.com/valid",
            },
            {
                # Missing required fields
                "tender_title": "",
            },
        ]

        valid, invalid = ValidationService.validate_batch(opps, strict=False)

        assert len(valid) == 2  # Both allowed through
        assert len(invalid) == 0

    def test_validate_batch_empty(self):
        """Should handle empty batch."""
        valid, invalid = ValidationService.validate_batch([], strict=True)

        assert len(valid) == 0
        assert len(invalid) == 0


class TestPlatformMatch:
    """Test platform matching validation."""

    def test_platform_match_valid(self):
        """Should validate matching platform."""
        opp = {
            "source_platform": "ccgp_central",
            "tender_title": "Project",
            "publication_date": datetime(2025, 10, 15, tzinfo=timezone.utc),
            "opportunity_url": "https://example.com",
        }

        is_valid, errors = ValidationService.validate_platform_match(
            opp, "ccgp_central"
        )

        assert is_valid is True
        assert len(errors) == 0

    def test_platform_match_mismatch(self):
        """Should reject mismatched platform."""
        opp = {
            "source_platform": "shanghai_zfcg",
            "tender_title": "Project",
            "publication_date": datetime(2025, 10, 15, tzinfo=timezone.utc),
            "opportunity_url": "https://example.com",
        }

        is_valid, errors = ValidationService.validate_platform_match(
            opp, "ccgp_central"
        )

        assert is_valid is False
        assert any("mismatch" in err for err in errors)
