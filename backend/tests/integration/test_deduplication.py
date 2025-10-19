"""Integration test for deduplication logic.

This test verifies the deduplication service behavior following TDD discipline.
This test is written FIRST and MUST FAIL before implementation begins.

Test Scope (per FR-002):
- Composite hash generation (notice_id + platform)
- Duplicate detection across platforms
- Duplicate detection within same platform (rare but possible)
- Hash determinism and collision resistance
- Batch deduplication performance
- Edge cases: similar titles, same agency, different dates

Deduplication Strategy (per FR-002):
- Hash algorithm: MD5 of composite key
- Composite key: normalized_title + publishing_agency + publication_date
- Normalization: lowercase, whitespace trim, punctuation removal
- Collision handling: Accept false negatives over false positives
- Performance target: <100ms for 1000 opportunity batch

Hash Examples:
- CCGP: "某市政府办公软件采购项目" + "某市财政局" + "2024-10-15" → hash
- Shanghai: "某市政府办公软件采购项目" + "某市财政局" + "2024-10-15" → same hash (duplicate)
- Shanghai: "某市政府办公软件采购项目" + "某市财政局" + "2024-10-16" → different hash (not duplicate)
"""
import pytest
from datetime import datetime, timezone, timedelta
from decimal import Decimal


class TestDeduplicationIntegration:
    """Integration tests for opportunity deduplication service."""

    @pytest.mark.asyncio
    async def test_duplicate_detection_across_platforms(self, db_session):
        """Deduplicator MUST detect identical opportunities from different platforms.

        Tests FR-002 composite hash:
        - Same title, agency, publication date on CCGP and Shanghai
        - Different platform IDs (noticeId vs bidId)
        - Hash collision detection
        - First occurrence kept, subsequent skipped
        """
        from src.services.aggregation.deduplicator import DeduplicationService
        from src.models.opportunity import Opportunity

        dedup_service = DeduplicationService(db_session)

        # Opportunity 1: CCGP platform
        opp1 = {
            "source_platform": "ccgp_central",
            "tender_title": "某市医疗设备采购项目",
            "publishing_agency": "某市卫生健康委员会",
            "publication_date": datetime(2024, 10, 15, 9, 0, 0, tzinfo=timezone.utc),
            "budget_min": Decimal("2000000.00"),
            "budget_currency": "CNY",
            "opportunity_url": "https://www.ccgp.gov.cn/notice/123456",
        }

        # Opportunity 2: Shanghai platform (same content, different source)
        opp2 = {
            "source_platform": "shanghai_zfcg",
            "tender_title": "某市医疗设备采购项目",  # Identical title
            "publishing_agency": "某市卫生健康委员会",  # Identical agency
            "publication_date": datetime(2024, 10, 15, 9, 0, 0, tzinfo=timezone.utc),  # Same date
            "budget_min": Decimal("2000000.00"),
            "budget_currency": "CNY",
            "opportunity_url": "https://www.ccgp-shanghai.gov.cn/project/SH-001",
            "region": "上海市",
        }

        # Check deduplication
        is_dup_1, hash_1 = await dedup_service.is_duplicate(opp1)
        assert is_dup_1 is False, "First opportunity must not be duplicate"

        # Insert first opportunity
        await dedup_service.insert_opportunity(opp1, hash_1)

        # Check second opportunity
        is_dup_2, hash_2 = await dedup_service.is_duplicate(opp2)
        assert is_dup_2 is True, "Second opportunity must be detected as duplicate"
        assert hash_1 == hash_2, "Composite hashes must match for duplicates"

    @pytest.mark.asyncio
    async def test_unique_opportunities_with_similar_titles(self, db_session):
        """Deduplicator MUST NOT falsely flag similar but distinct opportunities.

        Tests FR-002 specificity:
        - Similar titles but different agencies → unique
        - Same title and agency but different dates → unique
        - Minor title variations (punctuation, whitespace) → unique after normalization
        """
        from src.services.aggregation.deduplicator import DeduplicationService

        dedup_service = DeduplicationService(db_session)

        # Opportunity 1
        opp1 = {
            "source_platform": "ccgp_central",
            "tender_title": "某市医疗设备采购项目",
            "publishing_agency": "某市卫生健康委员会",
            "publication_date": datetime(2024, 10, 15, 9, 0, 0, tzinfo=timezone.utc),
            "budget_min": Decimal("2000000.00"),
            "budget_currency": "CNY",
            "opportunity_url": "https://www.ccgp.gov.cn/notice/123456",
        }

        # Opportunity 2: Different agency (NOT a duplicate)
        opp2 = {
            "source_platform": "shanghai_zfcg",
            "tender_title": "某市医疗设备采购项目",  # Same title
            "publishing_agency": "某区卫生健康委员会",  # Different agency
            "publication_date": datetime(2024, 10, 15, 9, 0, 0, tzinfo=timezone.utc),
            "budget_min": Decimal("1500000.00"),
            "budget_currency": "CNY",
            "opportunity_url": "https://www.ccgp-shanghai.gov.cn/project/SH-002",
            "region": "上海市",
        }

        # Opportunity 3: Different date (NOT a duplicate)
        opp3 = {
            "source_platform": "guangdong_zfcg",
            "tender_title": "某市医疗设备采购项目",  # Same title
            "publishing_agency": "某市卫生健康委员会",  # Same agency
            "publication_date": datetime(2024, 10, 16, 9, 0, 0, tzinfo=timezone.utc),  # Different date
            "budget_min": Decimal("2000000.00"),
            "budget_currency": "CNY",
            "opportunity_url": "https://gdggzy.gov.cn/project/GD-003",
            "region": "广东省",
        }

        # Insert first opportunity
        is_dup_1, hash_1 = await dedup_service.is_duplicate(opp1)
        assert is_dup_1 is False
        await dedup_service.insert_opportunity(opp1, hash_1)

        # Check second opportunity (different agency)
        is_dup_2, hash_2 = await dedup_service.is_duplicate(opp2)
        assert is_dup_2 is False, "Different agency must not be duplicate"
        assert hash_1 != hash_2, "Hashes must differ for different agencies"

        # Check third opportunity (different date)
        is_dup_3, hash_3 = await dedup_service.is_duplicate(opp3)
        assert is_dup_3 is False, "Different publication date must not be duplicate"
        assert hash_1 != hash_3, "Hashes must differ for different dates"

    @pytest.mark.asyncio
    async def test_hash_normalization_handles_whitespace_and_punctuation(self, db_session):
        """Deduplicator MUST normalize titles to detect duplicates with minor variations.

        Tests normalization rules:
        - Extra whitespace → trimmed
        - Chinese punctuation (。、！) → removed
        - English punctuation (.,!) → removed
        - Case insensitivity → lowercase
        - Title variations still detected as duplicates
        """
        from src.services.aggregation.deduplicator import DeduplicationService

        dedup_service = DeduplicationService(db_session)

        # Opportunity 1: Base version
        opp1 = {
            "source_platform": "ccgp_central",
            "tender_title": "某市医疗设备采购项目",
            "publishing_agency": "某市卫生健康委员会",
            "publication_date": datetime(2024, 10, 15, 9, 0, 0, tzinfo=timezone.utc),
            "budget_min": Decimal("2000000.00"),
            "budget_currency": "CNY",
            "opportunity_url": "https://www.ccgp.gov.cn/notice/123456",
        }

        # Opportunity 2: Extra whitespace and punctuation
        opp2 = {
            "source_platform": "shanghai_zfcg",
            "tender_title": "  某市医疗设备采购项目。  ",  # Extra space + Chinese period
            "publishing_agency": "某市卫生健康委员会",
            "publication_date": datetime(2024, 10, 15, 9, 0, 0, tzinfo=timezone.utc),
            "budget_min": Decimal("2000000.00"),
            "budget_currency": "CNY",
            "opportunity_url": "https://www.ccgp-shanghai.gov.cn/project/SH-004",
            "region": "上海市",
        }

        # Insert first opportunity
        is_dup_1, hash_1 = await dedup_service.is_duplicate(opp1)
        await dedup_service.insert_opportunity(opp1, hash_1)

        # Check normalized duplicate
        is_dup_2, hash_2 = await dedup_service.is_duplicate(opp2)
        assert is_dup_2 is True, "Normalization must detect duplicate despite variations"
        assert hash_1 == hash_2, "Normalized hashes must match"

    @pytest.mark.asyncio
    async def test_hash_determinism_for_same_opportunity(self, db_session):
        """Hash generation MUST be deterministic (FR-002).

        Tests hash stability:
        - Same input → same hash (always)
        - Hash format: 32-character MD5 hex string
        - Alphanumeric characters only
        """
        from src.services.aggregation.deduplicator import DeduplicationService

        dedup_service = DeduplicationService(db_session)

        opp = {
            "source_platform": "ccgp_central",
            "tender_title": "某市医疗设备采购项目",
            "publishing_agency": "某市卫生健康委员会",
            "publication_date": datetime(2024, 10, 15, 9, 0, 0, tzinfo=timezone.utc),
            "budget_min": Decimal("2000000.00"),
            "budget_currency": "CNY",
            "opportunity_url": "https://www.ccgp.gov.cn/notice/123456",
        }

        # Generate hash multiple times
        _, hash_1 = await dedup_service.is_duplicate(opp)
        _, hash_2 = await dedup_service.is_duplicate(opp)
        _, hash_3 = await dedup_service.is_duplicate(opp)

        # Verify determinism
        assert hash_1 == hash_2 == hash_3, "Hash must be deterministic"

        # Verify format
        assert isinstance(hash_1, str), "Hash must be string"
        assert len(hash_1) == 32, "Hash must be 32-character MD5 hex"
        assert hash_1.isalnum(), "Hash must be alphanumeric"

    @pytest.mark.asyncio
    async def test_batch_deduplication_performance(self, db_session):
        """Batch deduplication MUST process 1000 opportunities in <100ms.

        Tests performance requirements:
        - Batch processing API
        - Hash generation efficiency
        - Database query optimization
        - Target: <100ms for 1000 opportunities
        """
        from src.services.aggregation.deduplicator import DeduplicationService
        import time

        dedup_service = DeduplicationService(db_session)

        # Generate 1000 test opportunities
        test_opportunities = []
        for i in range(1000):
            opp = {
                "source_platform": "ccgp_central",
                "tender_title": f"测试项目 {i}",
                "publishing_agency": f"测试机构 {i % 100}",  # Some duplicates
                "publication_date": datetime(2024, 10, 15, 9, 0, 0, tzinfo=timezone.utc),
                "budget_min": Decimal("1000000.00"),
                "budget_currency": "CNY",
                "opportunity_url": f"https://www.ccgp.gov.cn/notice/{i}",
            }
            test_opportunities.append(opp)

        # Measure batch deduplication time
        start_time = time.time()
        results = await dedup_service.batch_check_duplicates(test_opportunities)
        elapsed_ms = (time.time() - start_time) * 1000

        # Verify performance
        assert elapsed_ms < 100, f"Batch deduplication must complete in <100ms, took {elapsed_ms:.2f}ms"
        assert len(results) == 1000, "Must process all 1000 opportunities"

    @pytest.mark.asyncio
    async def test_duplicate_within_same_platform(self, db_session):
        """Deduplicator MUST detect rare same-platform duplicates.

        Tests edge case:
        - Platform publishes same opportunity twice (rare bug)
        - Different notice IDs but identical content
        - Deduplication catches both cross-platform and same-platform duplicates
        """
        from src.services.aggregation.deduplicator import DeduplicationService

        dedup_service = DeduplicationService(db_session)

        # Opportunity 1: CCGP notice ID 123456
        opp1 = {
            "source_platform": "ccgp_central",
            "tender_title": "某市医疗设备采购项目",
            "publishing_agency": "某市卫生健康委员会",
            "publication_date": datetime(2024, 10, 15, 9, 0, 0, tzinfo=timezone.utc),
            "budget_min": Decimal("2000000.00"),
            "budget_currency": "CNY",
            "opportunity_url": "https://www.ccgp.gov.cn/notice/123456",
        }

        # Opportunity 2: CCGP notice ID 789012 (same content, different ID)
        opp2 = {
            "source_platform": "ccgp_central",
            "tender_title": "某市医疗设备采购项目",
            "publishing_agency": "某市卫生健康委员会",
            "publication_date": datetime(2024, 10, 15, 9, 0, 0, tzinfo=timezone.utc),
            "budget_min": Decimal("2000000.00"),
            "budget_currency": "CNY",
            "opportunity_url": "https://www.ccgp.gov.cn/notice/789012",  # Different ID
        }

        # Insert first opportunity
        is_dup_1, hash_1 = await dedup_service.is_duplicate(opp1)
        assert is_dup_1 is False
        await dedup_service.insert_opportunity(opp1, hash_1)

        # Check second opportunity (same platform, same content)
        is_dup_2, hash_2 = await dedup_service.is_duplicate(opp2)
        assert is_dup_2 is True, "Same-platform duplicate must be detected"
        assert hash_1 == hash_2, "Hashes must match regardless of notice ID"

    @pytest.mark.asyncio
    async def test_null_field_handling_in_hash_generation(self, db_session):
        """Deduplicator MUST handle NULL optional fields gracefully.

        Tests edge case:
        - Opportunities with missing budget, deadline, etc.
        - Hash generation does not fail
        - NULL fields treated consistently in hash computation
        """
        from src.services.aggregation.deduplicator import DeduplicationService

        dedup_service = DeduplicationService(db_session)

        # Opportunity 1: Minimal required fields only
        opp1 = {
            "source_platform": "ccgp_central",
            "tender_title": "某市医疗设备采购项目",
            "publishing_agency": "某市卫生健康委员会",
            "publication_date": datetime(2024, 10, 15, 9, 0, 0, tzinfo=timezone.utc),
            # Missing: budget_min, budget_max, deadline
            "opportunity_url": "https://www.ccgp.gov.cn/notice/123456",
        }

        # Opportunity 2: Same content, also missing optional fields
        opp2 = {
            "source_platform": "shanghai_zfcg",
            "tender_title": "某市医疗设备采购项目",
            "publishing_agency": "某市卫生健康委员会",
            "publication_date": datetime(2024, 10, 15, 9, 0, 0, tzinfo=timezone.utc),
            "opportunity_url": "https://www.ccgp-shanghai.gov.cn/project/SH-005",
            "region": "上海市",
        }

        # Hash generation must not fail
        is_dup_1, hash_1 = await dedup_service.is_duplicate(opp1)
        assert is_dup_1 is False, "First opportunity must not be duplicate"
        await dedup_service.insert_opportunity(opp1, hash_1)

        # Check duplicate with NULL fields
        is_dup_2, hash_2 = await dedup_service.is_duplicate(opp2)
        assert is_dup_2 is True, "Duplicate detection must work with NULL fields"
        assert hash_1 == hash_2, "NULL fields must be handled consistently"

    @pytest.mark.asyncio
    async def test_hash_collision_resistance(self, db_session):
        """Hash generation MUST have low collision rate for distinct opportunities.

        Tests collision resistance:
        - 1000 distinct opportunities
        - All hashes must be unique
        - No false positive duplicates
        """
        from src.services.aggregation.deduplicator import DeduplicationService

        dedup_service = DeduplicationService(db_session)

        # Generate 1000 distinct opportunities
        hashes = set()
        for i in range(1000):
            opp = {
                "source_platform": "ccgp_central",
                "tender_title": f"项目 {i}",  # Unique titles
                "publishing_agency": "某市财政局",
                "publication_date": datetime(2024, 10, 15, 9, 0, 0, tzinfo=timezone.utc),
                "budget_min": Decimal("1000000.00"),
                "budget_currency": "CNY",
                "opportunity_url": f"https://www.ccgp.gov.cn/notice/{i}",
            }

            _, hash_val = await dedup_service.is_duplicate(opp)
            hashes.add(hash_val)

        # Verify no collisions
        assert len(hashes) == 1000, "All hashes must be unique (no collisions)"
