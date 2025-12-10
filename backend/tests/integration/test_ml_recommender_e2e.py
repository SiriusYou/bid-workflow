"""E2E integration tests for FR-035 ML recommender formula with real historical data.

T-ML-02: Validates the complete FR-035 priority scoring formula with REAL database queries
for historical win rate calculation (vs. mocked unit tests in test_ml_recommender.py).

FR-035 Formula: priority_score = (keyword_overlap × 0.6) + (historical_win_rate × 0.4)

Prerequisites (all verified complete):
- T-ML-01: Tender model with `region`, `procurement_category` indexed columns
- Tender.calculate_win_rate() method (90-day window, 30-sample minimum)
- MLRecommender._calculate_category_win_rate() integration
"""

import pytest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4, UUID
from typing import List

from sqlalchemy.ext.asyncio import AsyncSession

from src.models.tender import Tender
from src.models.subscription import Subscription
from src.models.opportunity import Opportunity
from src.services.ml.recommender import MLRecommender, ConfidenceTier


# =============================================================================
# Helper Functions for Test Data Creation
# =============================================================================


async def create_tender_history(
    db_session: AsyncSession,
    region: str,
    procurement_category: str,
    won_count: int,
    lost_count: int,
) -> List[Tender]:
    """Create historical tender records for win rate calculation.

    Creates tenders within the 90-day window required by FR-035.
    Each tender has a determined outcome (won/lost) for win rate calculation.

    Args:
        db_session: Database session
        region: Region for category filtering (e.g., "北京市")
        procurement_category: Category for filtering (e.g., "IT服务")
        won_count: Number of won tenders to create
        lost_count: Number of lost tenders to create

    Returns:
        List of created Tender objects
    """
    tenders = []
    # Create within 90-day window (FR-035 spec.md line 247)
    base_date = datetime.now(timezone.utc) - timedelta(days=30)

    total = won_count + lost_count
    for i in range(total):
        outcome = "won" if i < won_count else "lost"
        tender = Tender(
            title=f"Test Tender {i} - {region} - {procurement_category}",
            region=region,
            procurement_category=procurement_category,
            bid_outcome=outcome,
            outcome_date=base_date - timedelta(days=i),
            status="archived",
            budget_currency="CNY",
        )
        db_session.add(tender)
        tenders.append(tender)

    await db_session.commit()
    return tenders


async def create_test_subscription(
    db_session: AsyncSession,
    user_id: UUID,
    keywords: List[str],
    regions: List[str],
    min_budget: float = 100000.0,
    max_budget: float = 1000000.0,
) -> Subscription:
    """Create subscription matching test criteria.

    Args:
        db_session: Database session
        user_id: Owner user UUID
        keywords: Keywords to match against opportunity titles
        regions: Regions to filter opportunities
        min_budget: Minimum budget filter
        max_budget: Maximum budget filter

    Returns:
        Created Subscription object
    """
    subscription = Subscription(
        owner_user_id=user_id,
        name=f"Test Subscription - {keywords[0] if keywords else 'default'}",
        keywords=keywords,
        regions=regions,
        min_budget=Decimal(str(min_budget)),
        max_budget=Decimal(str(max_budget)),
        is_active=True,
        notification_channels={"email": True},
        notification_frequency="realtime",
    )
    db_session.add(subscription)
    await db_session.commit()
    await db_session.refresh(subscription)
    return subscription


async def create_matching_opportunity(
    db_session: AsyncSession,
    region: str,
    procurement_category: str,
    title: str,
    budget_max: float = 500000.0,
    publishing_agency: str = "测试采购中心",
) -> Opportunity:
    """Create opportunity that matches subscription criteria.

    Args:
        db_session: Database session
        region: Region for opportunity
        procurement_category: Category for win rate lookup
        title: Tender title (should contain subscription keywords)
        budget_max: Maximum budget
        publishing_agency: Publishing agency name

    Returns:
        Created Opportunity object
    """
    now = datetime.now(timezone.utc)
    opportunity = Opportunity(
        source_platform="ccgp_central",
        tender_title=title,
        publishing_agency=publishing_agency,
        region=region,
        procurement_category=procurement_category,
        budget_min=Decimal(str(budget_max * 0.8)),
        budget_max=Decimal(str(budget_max)),
        budget_currency="CNY",
        publication_date=now - timedelta(days=3),
        deadline=now + timedelta(days=30),
        opportunity_url=f"https://example.com/opportunity/{uuid4()}",
        status="active",
    )
    db_session.add(opportunity)
    await db_session.commit()
    await db_session.refresh(opportunity)
    return opportunity


# =============================================================================
# E2E Test Class: FR-035 Formula Integration Tests
# =============================================================================


class TestMLRecommenderE2EFormula:
    """FR-035 E2E integration tests with real historical data.

    Validates: priority_score = (keyword_overlap × 0.6) + (win_rate × 0.4)

    Unlike unit tests (test_ml_recommender.py) which mock win rate calculation,
    these tests create real Tender records and verify the full formula flow.
    """

    @pytest.mark.asyncio
    async def test_formula_with_real_historical_win_rate(self, db_session: AsyncSession):
        """Test FR-035 formula with sufficient historical data (30+ samples).

        Setup:
            - 40 tenders: 25 won, 15 lost → win_rate = 0.625 (62.5%)
            - Subscription with keywords matching opportunity title, region, budget
            - Keyword overlap scoring (per recommender.py):
              * Title match (2.0) + Region match (1.0) + Budget match (1.0) = 4.0/5.5 ≈ 0.727

        Expected:
            - Historical win_rate = 25/40 = 0.625
            - keyword_overlap ≈ 0.727 (title + region + budget match)
            - FR-035 formula: score = (0.727 × 0.6) + (0.625 × 0.4) ≈ 0.686
            - Confidence tier: SUGGESTED (0.5-0.7) or RECOMMENDED if score rounds up
        """
        user_id = uuid4()
        region = "北京市"
        category = "IT服务"

        # Create 40 tenders (25 won, 15 lost) → 62.5% win rate
        await create_tender_history(
            db_session,
            region=region,
            procurement_category=category,
            won_count=25,
            lost_count=15,
        )

        # Create subscription with keywords that will match
        subscription = await create_test_subscription(
            db_session,
            user_id=user_id,
            keywords=["软件开发", "系统集成"],
            regions=[region],
        )

        # Create opportunity with matching title, region, budget
        opportunity = await create_matching_opportunity(
            db_session,
            region=region,
            procurement_category=category,
            title="软件开发项目招标公告",  # Contains "软件开发" keyword
            budget_max=500000.0,
        )

        # Get recommendations using real win rate calculation
        recommender = MLRecommender(db_session)
        recommendations = await recommender.get_recommendations(
            user_id=user_id,
            confidence_threshold=0.5,  # Low threshold to see all results
        )

        # Verify we got recommendations
        assert len(recommendations) >= 1, "Expected at least 1 recommendation"

        # Find our opportunity in results
        rec = next(
            (r for r in recommendations if r["opportunity_id"] == str(opportunity.id)),
            None,
        )
        assert rec is not None, f"Expected opportunity {opportunity.id} in recommendations"

        # Verify historical win rate was calculated from real data
        assert rec["category_win_rate"] is not None, "Expected real win_rate, got None"
        assert 0.62 <= rec["category_win_rate"] <= 0.63, (
            f"Expected win_rate ~0.625 (25/40), got {rec['category_win_rate']}"
        )

        # Verify FR-035 formula was applied correctly
        # Keyword overlap ≈ 0.727 (title 2.0 + region 1.0 + budget 1.0) / 5.5
        # score = (0.727 × 0.6) + (0.625 × 0.4) = 0.436 + 0.25 = 0.686
        keyword_overlap = rec["matching_rationale"]["keyword_overlap_score"]
        expected_score = (keyword_overlap * 0.6) + (rec["category_win_rate"] * 0.4)
        assert abs(rec["confidence_score"] - expected_score) < 0.01, (
            f"FR-035 formula mismatch: expected {expected_score:.3f}, got {rec['confidence_score']}"
        )

        # Verify score is reasonable given our inputs
        assert 0.65 <= rec["confidence_score"] <= 0.75, (
            f"Expected score ~0.686 with partial match and 62.5% win rate, got {rec['confidence_score']}"
        )

        # Verify confidence tier classification matches score
        if rec["confidence_score"] >= 0.7:
            assert rec["confidence_tier"] == ConfidenceTier.RECOMMENDED
        else:
            assert rec["confidence_tier"] == ConfidenceTier.SUGGESTED

    @pytest.mark.asyncio
    async def test_fallback_to_default_with_insufficient_samples(
        self, db_session: AsyncSession
    ):
        """Test fallback to WIN_RATE_DEFAULT (0.3) with insufficient historical data.

        Setup:
            - 10 tenders (< 30 minimum for statistical validity)
            - Full keyword match → keyword_overlap = 1.0

        Expected:
            - win_rate defaults to 0.3 (WIN_RATE_DEFAULT per FR-035)
            - FR-035 formula: score = (1.0 × 0.6) + (0.3 × 0.4) = 0.72
            - Confidence tier: RECOMMENDED (0.7-0.85)
        """
        user_id = uuid4()
        region = "上海市"
        category = "工程咨询"

        # Create only 10 tenders (< 30 minimum)
        await create_tender_history(
            db_session,
            region=region,
            procurement_category=category,
            won_count=7,
            lost_count=3,
        )

        subscription = await create_test_subscription(
            db_session,
            user_id=user_id,
            keywords=["工程咨询", "设计服务"],
            regions=[region],
        )

        opportunity = await create_matching_opportunity(
            db_session,
            region=region,
            procurement_category=category,
            title="工程咨询服务采购项目",
            budget_max=300000.0,
        )

        recommender = MLRecommender(db_session)
        recommendations = await recommender.get_recommendations(
            user_id=user_id,
            confidence_threshold=0.5,
        )

        assert len(recommendations) >= 1

        rec = next(
            (r for r in recommendations if r["opportunity_id"] == str(opportunity.id)),
            None,
        )
        assert rec is not None

        # Verify win_rate returned None (insufficient samples)
        assert rec["category_win_rate"] is None, (
            f"Expected None for insufficient samples (<30), got {rec['category_win_rate']}"
        )

        # Verify rationale shows default was used
        assert rec["matching_rationale"]["win_rate_source"] == "default", (
            f"Expected 'default' source, got {rec['matching_rationale']['win_rate_source']}"
        )
        assert rec["matching_rationale"]["historical_win_rate"] == 0.3, (
            f"Expected default 0.3, got {rec['matching_rationale']['historical_win_rate']}"
        )

    @pytest.mark.asyncio
    async def test_category_specific_win_rates(self, db_session: AsyncSession):
        """Test that different categories get their specific historical win rates.

        Setup:
            - Category A (IT服务): 30 tenders (24 won, 6 lost) → 80% win rate
            - Category B (工程): 30 tenders (9 won, 21 lost) → 30% win rate
            - One opportunity per category, same keyword match

        Expected:
            - IT服务 opportunity gets higher score (due to 80% win rate)
            - 工程 opportunity gets lower score (due to 30% win rate)
        """
        user_id = uuid4()
        region = "广东省"

        # Category A: High win rate (80%)
        await create_tender_history(
            db_session,
            region=region,
            procurement_category="IT服务",
            won_count=24,
            lost_count=6,
        )

        # Category B: Low win rate (30%)
        await create_tender_history(
            db_session,
            region=region,
            procurement_category="工程",
            won_count=9,
            lost_count=21,
        )

        subscription = await create_test_subscription(
            db_session,
            user_id=user_id,
            keywords=["采购项目"],
            regions=[region],
        )

        # Create opportunities in both categories
        opp_it = await create_matching_opportunity(
            db_session,
            region=region,
            procurement_category="IT服务",
            title="采购项目-IT系统",
            budget_max=500000.0,
        )

        opp_eng = await create_matching_opportunity(
            db_session,
            region=region,
            procurement_category="工程",
            title="采购项目-工程建设",
            budget_max=500000.0,
        )

        recommender = MLRecommender(db_session)
        recommendations = await recommender.get_recommendations(
            user_id=user_id,
            confidence_threshold=0.5,
        )

        # Find both opportunities
        rec_it = next(
            (r for r in recommendations if r["opportunity_id"] == str(opp_it.id)),
            None,
        )
        rec_eng = next(
            (r for r in recommendations if r["opportunity_id"] == str(opp_eng.id)),
            None,
        )

        assert rec_it is not None, "IT opportunity should be in recommendations"
        assert rec_eng is not None, "Engineering opportunity should be in recommendations"

        # Verify category-specific win rates
        assert rec_it["category_win_rate"] is not None
        assert 0.79 <= rec_it["category_win_rate"] <= 0.81, (
            f"IT category should have ~80% win rate, got {rec_it['category_win_rate']}"
        )

        assert rec_eng["category_win_rate"] is not None
        assert 0.29 <= rec_eng["category_win_rate"] <= 0.31, (
            f"Engineering category should have ~30% win rate, got {rec_eng['category_win_rate']}"
        )

        # IT opportunity should have higher confidence score due to higher win rate
        assert rec_it["confidence_score"] > rec_eng["confidence_score"], (
            f"IT score ({rec_it['confidence_score']}) should be higher than "
            f"Engineering score ({rec_eng['confidence_score']}) due to win rate difference"
        )

    @pytest.mark.asyncio
    async def test_win_rate_included_in_recommendation_payload(
        self, db_session: AsyncSession
    ):
        """Verify category_win_rate and matching_rationale fields are populated.

        This test validates the explainability requirements of FR-035:
        - category_win_rate field in recommendation payload
        - matching_rationale contains historical_win_rate and source
        - algorithm_version is set
        """
        user_id = uuid4()
        region = "浙江省"
        category = "政府采购"

        # Create sufficient history for real win rate
        await create_tender_history(
            db_session,
            region=region,
            procurement_category=category,
            won_count=20,
            lost_count=10,
        )

        subscription = await create_test_subscription(
            db_session,
            user_id=user_id,
            keywords=["政府采购"],
            regions=[region],
        )

        opportunity = await create_matching_opportunity(
            db_session,
            region=region,
            procurement_category=category,
            title="政府采购服务项目",
            budget_max=400000.0,
        )

        recommender = MLRecommender(db_session)
        recommendations = await recommender.get_recommendations(
            user_id=user_id,
            confidence_threshold=0.5,
        )

        rec = next(
            (r for r in recommendations if r["opportunity_id"] == str(opportunity.id)),
            None,
        )
        assert rec is not None

        # Verify all FR-035 explainability fields are present
        assert "category_win_rate" in rec, "category_win_rate field missing"
        assert "confidence_score" in rec, "confidence_score field missing"
        assert "confidence_tier" in rec, "confidence_tier field missing"
        assert "matching_rationale" in rec, "matching_rationale field missing"
        assert "algorithm_version" in rec, "algorithm_version field missing"
        assert "scored_at" in rec, "scored_at field missing"

        # Verify matching_rationale structure
        rationale = rec["matching_rationale"]
        assert "matched_keywords" in rationale, "matched_keywords missing from rationale"
        assert "keyword_overlap_score" in rationale, "keyword_overlap_score missing"
        assert "historical_win_rate" in rationale, "historical_win_rate missing"
        assert "win_rate_source" in rationale, "win_rate_source missing"
        assert "subscription_name" in rationale, "subscription_name missing"

        # Verify algorithm version format
        assert rec["algorithm_version"] == "keyword_overlap_v1", (
            f"Expected 'keyword_overlap_v1', got {rec['algorithm_version']}"
        )

        # Verify scored_at is recent (5 min window for slow CI/clock skew)
        assert isinstance(rec["scored_at"], datetime), "scored_at should be datetime"
        time_diff = datetime.now(timezone.utc) - rec["scored_at"]
        assert time_diff.total_seconds() < 300, "scored_at should be within last 5 minutes"
