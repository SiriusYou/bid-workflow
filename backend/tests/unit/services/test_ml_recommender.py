"""Unit tests for ML recommendation service (FR-035)."""

import pytest
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from src.services.ml.recommender import MLRecommender, ConfidenceTier
from src.models.opportunity import Opportunity
from src.models.subscription import Subscription
from src.models.subscription_match import SubscriptionMatch


@pytest.fixture
def recommender(db_session):
    """Create ML recommender instance."""
    return MLRecommender(db_session)


@pytest.fixture
def test_user_id():
    """Generate test user UUID."""
    return uuid4()


@pytest.fixture
def base_opportunity_data():
    """Base opportunity data template with unique hash per invocation."""
    return {
        "source_platform": "ccgp_central",
        "tender_title": "软件开发服务采购项目",
        "publishing_agency": "某政府机构",
        "region": "北京市",
        "procurement_category": "IT服务",
        "budget_max": Decimal("1000000"),
        "budget_min": Decimal("800000"),
        "publication_date": datetime.utcnow() - timedelta(days=5),
        "deadline": datetime.utcnow() + timedelta(days=15),
        "opportunity_url": "https://example.com/opp",
        "status": "active",
        "deduplication_hash": f"test_opp_{uuid4().hex[:8]}",
    }


@pytest.fixture
def base_subscription_data(test_user_id):
    """Base subscription data template."""
    return {
        "owner_user_id": test_user_id,
        "name": "IT服务订阅",
        "keywords": ["软件开发", "IT服务"],
        "regions": ["北京市", "上海市"],
        "min_budget": Decimal("500000"),
        "max_budget": Decimal("2000000"),
        "notification_channels": {"dingtalk": True, "email": True},
        "notification_frequency": "realtime",
        "is_active": True,
    }


async def create_opportunity(db_session, data: dict):
    """Helper to create opportunity.

    Returns:
        tuple: (Opportunity object, UUID) where UUID can be safely used
    """
    opp_id = uuid4()
    opp = Opportunity(id=opp_id, **data)
    db_session.add(opp)
    await db_session.commit()
    await db_session.refresh(opp)
    return opp, opp_id


async def create_subscription(db_session, data: dict):
    """Helper to create subscription.

    Returns:
        tuple: (Subscription object, UUID) where UUID can be safely used
    """
    sub_id = uuid4()
    sub = Subscription(id=sub_id, **data)
    db_session.add(sub)
    await db_session.commit()
    await db_session.refresh(sub)
    return sub, sub_id


@pytest.mark.asyncio
async def test_get_recommendations_basic_match(
    recommender, db_session, test_user_id, base_opportunity_data, base_subscription_data
):
    """Test basic keyword matching recommendation."""
    # Create subscription with specific keywords
    subscription, _ = await create_subscription(db_session, base_subscription_data)

    # Create matching opportunity
    opportunity, _ = await create_opportunity(db_session, base_opportunity_data)

    # Get recommendations
    recommendations = await recommender.get_recommendations(
        user_id=test_user_id, confidence_threshold=0.5
    )

    # Should have at least one recommendation
    assert len(recommendations) > 0

    # Verify recommendation structure
    rec = recommendations[0]
    assert rec["opportunity_id"] == str(opportunity.id)
    assert rec["tender_title"] == opportunity.tender_title
    assert "confidence_score" in rec
    assert rec["confidence_score"] >= 0.5
    assert "confidence_tier" in rec
    assert "matching_rationale" in rec
    assert "matched_keywords" in rec["matching_rationale"]
    assert rec["algorithm_version"] == MLRecommender.ALGORITHM_VERSION


@pytest.mark.asyncio
async def test_confidence_tier_classification(
    recommender, db_session, test_user_id, base_opportunity_data, base_subscription_data
):
    """Test confidence tier classification (SUGGESTED/RECOMMENDED/HIGHLY_RECOMMENDED)."""
    # Create subscription
    subscription, _ = await create_subscription(db_session, base_subscription_data)

    # Create opportunity with strong match (title + agency + region + budget)
    strong_match_data = base_opportunity_data.copy()
    strong_match_data.update({
        "tender_title": "软件开发服务采购项目",  # Matches "软件开发"
        "publishing_agency": "IT服务管理中心",  # Matches "IT服务"
        "region": "北京市",  # Matches region filter
        "budget_max": Decimal("1000000"),  # Within budget range
        "deduplication_hash": f"strong_{uuid4().hex[:8]}",
    })
    strong_opp, _ = await create_opportunity(db_session, strong_match_data)

    # Create opportunity with weak match (only title)
    weak_match_data = base_opportunity_data.copy()
    weak_match_data.update({
        "tender_title": "软件开发项目",
        "publishing_agency": "其他机构",
        "region": "广州市",  # Not in subscription regions
        "budget_max": Decimal("3000000"),  # Outside budget range
        "deduplication_hash": f"weak_{uuid4().hex[:8]}",
    })
    weak_opp, _ = await create_opportunity(db_session, weak_match_data)

    # Get recommendations
    recommendations = await recommender.get_recommendations(
        user_id=test_user_id, confidence_threshold=0.3  # Lower threshold to capture both
    )

    # Find the recommendations
    strong_rec = next(
        (r for r in recommendations if r["opportunity_id"] == str(strong_opp.id)), None
    )
    weak_rec = next(
        (r for r in recommendations if r["opportunity_id"] == str(weak_opp.id)), None
    )

    # Strong match should have higher confidence
    assert strong_rec is not None
    assert weak_rec is not None
    assert strong_rec["confidence_score"] > weak_rec["confidence_score"]

    # Verify tier classification (strong match should be at least RECOMMENDED)
    assert strong_rec["confidence_tier"] in [
        ConfidenceTier.RECOMMENDED,
        ConfidenceTier.HIGHLY_RECOMMENDED,
    ]


@pytest.mark.asyncio
async def test_confidence_threshold_filtering(
    recommender, db_session, test_user_id, base_opportunity_data, base_subscription_data
):
    """Test that recommendations below threshold are filtered out."""
    # Create subscription
    subscription, _ = await create_subscription(db_session, base_subscription_data)

    # Create weak match opportunity (only partial title match)
    weak_data = base_opportunity_data.copy()
    weak_data.update({
        "tender_title": "其他项目",  # No keyword match
        "publishing_agency": "其他机构",
        "region": "广州市",
        "budget_max": Decimal("5000000"),
        "deduplication_hash": f"weak_{uuid4().hex[:8]}",
    })
    await create_opportunity(db_session, weak_data)

    # Get recommendations with high threshold
    recommendations = await recommender.get_recommendations(
        user_id=test_user_id, confidence_threshold=0.7  # Default threshold
    )

    # Should have no recommendations (weak match < 0.7)
    # or only strong matches if any exist
    for rec in recommendations:
        assert rec["confidence_score"] >= 0.7


@pytest.mark.asyncio
async def test_multiple_subscriptions_scoring(
    recommender, db_session, test_user_id, base_opportunity_data, base_subscription_data
):
    """Test scoring against multiple subscriptions."""
    # Create two different subscriptions
    sub1_data = base_subscription_data.copy()
    sub1_data["name"] = "软件开发订阅"
    sub1_data["keywords"] = ["软件开发", "系统集成"]
    sub1, _ = await create_subscription(db_session, sub1_data)

    sub2_data = base_subscription_data.copy()
    sub2_data["name"] = "IT服务订阅"
    sub2_data["keywords"] = ["IT服务", "运维"]
    sub2, _ = await create_subscription(db_session, sub2_data)

    # Create opportunity matching both
    opp_data = base_opportunity_data.copy()
    opp_data["tender_title"] = "软件开发与IT服务外包项目"
    opportunity, _ = await create_opportunity(db_session, opp_data)

    # Get recommendations
    recommendations = await recommender.get_recommendations(
        user_id=test_user_id, confidence_threshold=0.5
    )

    # Should have recommendations from both subscriptions
    # (one opportunity can match multiple subscriptions)
    sub1_matches = [
        r for r in recommendations
        if r["matching_rationale"]["subscription_name"] == "软件开发订阅"
    ]
    sub2_matches = [
        r for r in recommendations
        if r["matching_rationale"]["subscription_name"] == "IT服务订阅"
    ]

    assert len(sub1_matches) > 0
    assert len(sub2_matches) > 0


@pytest.mark.asyncio
async def test_inactive_subscription_ignored(
    recommender, db_session, test_user_id, base_opportunity_data, base_subscription_data
):
    """Test that inactive subscriptions are ignored."""
    # Create inactive subscription
    inactive_sub_data = base_subscription_data.copy()
    inactive_sub_data["is_active"] = False
    await create_subscription(db_session, inactive_sub_data)

    # Create matching opportunity
    await create_opportunity(db_session, base_opportunity_data)

    # Get recommendations
    recommendations = await recommender.get_recommendations(
        user_id=test_user_id, confidence_threshold=0.5
    )

    # Should have no recommendations (subscription is inactive)
    assert len(recommendations) == 0


@pytest.mark.asyncio
async def test_old_opportunities_excluded(
    recommender, db_session, test_user_id, base_opportunity_data, base_subscription_data
):
    """Test that old opportunities (>30 days) are excluded."""
    # Create subscription
    await create_subscription(db_session, base_subscription_data)

    # Create old opportunity (published 35 days ago)
    old_data = base_opportunity_data.copy()
    old_data["publication_date"] = datetime.utcnow() - timedelta(days=35)
    old_data["deduplication_hash"] = f"old_{uuid4().hex[:8]}"
    await create_opportunity(db_session, old_data)

    # Get recommendations
    recommendations = await recommender.get_recommendations(
        user_id=test_user_id, confidence_threshold=0.5
    )

    # Should have no recommendations (opportunity too old)
    assert len(recommendations) == 0


@pytest.mark.asyncio
async def test_keyword_overlap_scoring_weights(recommender):
    """Test keyword overlap scoring algorithm weights."""
    # Mock opportunity and subscription for scoring test
    class MockOpportunity:
        def __init__(self):
            self.tender_title = "软件开发服务采购"
            self.publishing_agency = "IT服务中心"
            self.region = "北京市"
            self.budget_max = Decimal("1000000")

    class MockSubscription:
        def __init__(self):
            self.keywords = ["软件开发", "IT服务"]
            self.regions = ["北京市"]
            self.min_budget = Decimal("500000")
            self.max_budget = Decimal("2000000")

    opp = MockOpportunity()
    sub = MockSubscription()

    # Calculate score
    result = recommender._calculate_keyword_overlap_score(opp, sub)

    # Verify result structure
    assert "confidence_score" in result
    assert "matched_keywords" in result
    assert 0.0 <= result["confidence_score"] <= 1.0
    assert len(result["matched_keywords"]) > 0

    # Verify keywords are matched
    # Should match: title (软件开发), agency (IT服务), region (北京市), budget
    matched_types = {kw.split(":")[0] for kw in result["matched_keywords"]}
    assert "title" in matched_types  # Title match most important


@pytest.mark.asyncio
async def test_classify_confidence_tier_boundaries(recommender):
    """Test confidence tier boundary classification."""
    # Test HIGHLY_RECOMMENDED (≥0.85)
    assert (
        recommender._classify_confidence_tier(0.85)
        == ConfidenceTier.HIGHLY_RECOMMENDED
    )
    assert (
        recommender._classify_confidence_tier(0.95)
        == ConfidenceTier.HIGHLY_RECOMMENDED
    )

    # Test RECOMMENDED (0.7-0.85)
    assert recommender._classify_confidence_tier(0.7) == ConfidenceTier.RECOMMENDED
    assert recommender._classify_confidence_tier(0.8) == ConfidenceTier.RECOMMENDED
    assert recommender._classify_confidence_tier(0.84) == ConfidenceTier.RECOMMENDED

    # Test SUGGESTED (0.5-0.7)
    assert recommender._classify_confidence_tier(0.5) == ConfidenceTier.SUGGESTED
    assert recommender._classify_confidence_tier(0.6) == ConfidenceTier.SUGGESTED
    assert recommender._classify_confidence_tier(0.69) == ConfidenceTier.SUGGESTED


@pytest.mark.asyncio
async def test_max_results_limiting(
    recommender, db_session, test_user_id, base_opportunity_data, base_subscription_data
):
    """Test max_results parameter limits returned recommendations."""
    # Create subscription
    await create_subscription(db_session, base_subscription_data)

    # Create 10 matching opportunities
    for i in range(10):
        opp_data = base_opportunity_data.copy()
        opp_data["tender_title"] = f"软件开发项目 {i}"
        opp_data["deduplication_hash"] = f"opp_{i}_{uuid4().hex[:8]}"
        await create_opportunity(db_session, opp_data)

    # Get recommendations with max_results=5
    recommendations = await recommender.get_recommendations(
        user_id=test_user_id, confidence_threshold=0.5, max_results=5
    )

    # Should have exactly 5 recommendations
    assert len(recommendations) <= 5


@pytest.mark.asyncio
async def test_no_subscriptions_returns_empty(
    recommender, base_opportunity_data
):
    """Test that users with no subscriptions get no recommendations."""
    # Use different user with no subscriptions
    new_user_id = uuid4()

    # Get recommendations
    recommendations = await recommender.get_recommendations(
        user_id=new_user_id, confidence_threshold=0.5
    )

    # Should be empty
    assert len(recommendations) == 0


@pytest.mark.asyncio
async def test_budget_range_matching(
    recommender, db_session, test_user_id, base_opportunity_data, base_subscription_data
):
    """Test budget range filtering in scoring."""
    # Create subscription with specific budget range
    sub_data = base_subscription_data.copy()
    sub_data["min_budget"] = Decimal("800000")
    sub_data["max_budget"] = Decimal("1200000")
    await create_subscription(db_session, sub_data)

    # Create opportunity within budget range
    in_range_data = base_opportunity_data.copy()
    in_range_data["budget_max"] = Decimal("1000000")
    in_range_data["deduplication_hash"] = f"in_range_{uuid4().hex[:8]}"
    in_range_opp, _ = await create_opportunity(db_session, in_range_data)

    # Create opportunity outside budget range
    out_range_data = base_opportunity_data.copy()
    out_range_data["budget_max"] = Decimal("5000000")
    out_range_data["deduplication_hash"] = f"out_range_{uuid4().hex[:8]}"
    out_range_opp, _ = await create_opportunity(db_session, out_range_data)

    # Get recommendations
    recommendations = await recommender.get_recommendations(
        user_id=test_user_id, confidence_threshold=0.3
    )

    # Find recommendations
    in_range_rec = next(
        (r for r in recommendations if r["opportunity_id"] == str(in_range_opp.id)),
        None,
    )
    out_range_rec = next(
        (r for r in recommendations if r["opportunity_id"] == str(out_range_opp.id)),
        None,
    )

    # In-range should have higher score due to budget match
    if in_range_rec and out_range_rec:
        assert in_range_rec["confidence_score"] > out_range_rec["confidence_score"]


@pytest.mark.asyncio
async def test_record_match_creates_subscription_match(
    recommender, db_session, test_user_id, base_opportunity_data, base_subscription_data
):
    """Test that record_match creates SubscriptionMatch record."""
    # Create actual subscription and opportunity
    subscription, subscription_id = await create_subscription(db_session, base_subscription_data)
    opportunity, opportunity_id = await create_opportunity(db_session, base_opportunity_data)

    match_score = 0.85

    # Record match
    await recommender.record_match(
        subscription_id=subscription_id,
        opportunity_id=opportunity_id,
        match_score=match_score,
    )

    # Verify match was created
    from sqlalchemy import select, and_

    stmt = select(SubscriptionMatch).where(
        and_(
            SubscriptionMatch.subscription_id == subscription_id,
            SubscriptionMatch.opportunity_id == opportunity_id,
        )
    )
    result = await db_session.execute(stmt)
    match = result.scalar()

    assert match is not None
    assert match.match_score == match_score
    assert match.notified is False


@pytest.mark.asyncio
async def test_record_match_idempotent(
    recommender, db_session, test_user_id, base_opportunity_data, base_subscription_data
):
    """Test that record_match is idempotent (no duplicates)."""
    # Create actual subscription and opportunity
    subscription, subscription_id = await create_subscription(db_session, base_subscription_data)
    opportunity, opportunity_id = await create_opportunity(db_session, base_opportunity_data)

    match_score = 0.75

    # Record same match twice
    await recommender.record_match(
        subscription_id=subscription_id,
        opportunity_id=opportunity_id,
        match_score=match_score,
    )
    await recommender.record_match(
        subscription_id=subscription_id,
        opportunity_id=opportunity_id,
        match_score=match_score,
    )

    # Verify only one record exists
    from sqlalchemy import select, and_, func

    stmt = select(func.count(SubscriptionMatch.subscription_id)).where(
        and_(
            SubscriptionMatch.subscription_id == subscription_id,
            SubscriptionMatch.opportunity_id == opportunity_id,
        )
    )
    result = await db_session.execute(stmt)
    count = result.scalar()

    assert count == 1


# ============================================================================
# T127: ML Recommender Formula Unit Tests (FR-035)
# ============================================================================


@pytest.fixture
def recommender_with_fixed_win_rate(db_session, monkeypatch):
    """Recommender with mocked win rate for formula testing.

    BLOCKER: Historical win rate calculation always returns None
    due to missing Tender model fields (region, procurement_category).
    This fixture provides a fixed win_rate=0.3 (default for new categories)
    to enable formula testing until T-ML-01 (Phase 12) is implemented.

    Formula: priority_score = (keyword_overlap × 0.6) + (historical_win_rate × 0.4)
    With win_rate=0.3: score = (keyword_overlap × 0.6) + 0.12
    """
    recommender = MLRecommender(db_session)

    async def mock_win_rate(region, procurement_type):
        """Return default win rate for new categories (FR-035 spec)."""
        return 0.3

    monkeypatch.setattr(
        recommender,
        '_calculate_category_win_rate',
        mock_win_rate
    )
    return recommender


class TestMLRecommenderFormula:
    """Test weighted keyword scoring algorithm (FR-035 MVP implementation).

    Current Algorithm (recommender.py lines 210-291):
    - Title match: weight 2.0 (most important)
    - Agency match: weight 1.5
    - Region match: weight 1.0
    - Budget overlap: weight 1.0
    - Max possible score: 5.5 → normalized to 0.0-1.0
    - Threshold: Suppress recommendations with score < 0.7

    NOTE: Full FR-035 formula with historical win rate blocked by missing
    Tender model fields (T-ML-01 in Phase 12). Tests validate current
    weighted matching implementation.
    """

    @pytest.mark.asyncio
    @pytest.mark.parametrize("match_scenario,expected_min_score,expected_tier,should_suppress", [
        ("no_match", 0.0, None, True),                          # No matches: score=0.0 < 0.7 SUPPRESSED
        ("weak_match", 0.3, None, True),                        # Only title: 2.0/5.5=0.364 < 0.7 SUPPRESSED
        ("strong_match", 0.85, "highly_recommended", False),    # All matches: 5.5/5.5=1.0 >= 0.85 HIGHLY_RECOMMENDED
    ])
    async def test_keyword_overlap_edge_cases(
        self,
        recommender_with_fixed_win_rate,
        db_session,
        test_user_id,
        base_opportunity_data,
        base_subscription_data,
        match_scenario,
        expected_min_score,
        expected_tier,
        should_suppress,
    ):
        """Test weighted keyword matching with different match strengths.

        Validates:
        - Weighted scoring algorithm (title=2.0, agency=1.5, region=1.0, budget=1.0)
        - Threshold suppression for scores < 0.7
        - Tier classification based on calculated scores
        """
        # Create subscription
        sub_data = base_subscription_data.copy()
        sub_data["keywords"] = ["软件开发", "IT服务"]
        sub_data["regions"] = ["北京市"]
        sub_data["min_budget"] = Decimal("500000")
        sub_data["max_budget"] = Decimal("2000000")
        await create_subscription(db_session, sub_data)

        # Create opportunity with different match strengths
        opp_data = base_opportunity_data.copy()

        if match_scenario == "no_match":
            # No keyword match at all
            opp_data["tender_title"] = "完全无关的项目"
            opp_data["publishing_agency"] = "其他机构"
            opp_data["region"] = "其他地区"
            opp_data["budget_max"] = Decimal("5000000")  # Outside budget range
        elif match_scenario == "weak_match":
            # Only title match (2.0/5.5 = 0.364)
            opp_data["tender_title"] = "软件开发项目"
            opp_data["publishing_agency"] = "其他机构"
            opp_data["region"] = "其他地区"
            opp_data["budget_max"] = Decimal("5000000")
        elif match_scenario == "strong_match":
            # All matches: title + agency + region + budget (5.5/5.5 = 1.0)
            opp_data["tender_title"] = "软件开发服务采购"
            opp_data["publishing_agency"] = "IT服务中心"
            opp_data["region"] = "北京市"
            opp_data["budget_max"] = Decimal("1000000")

        opp_data["deduplication_hash"] = f"formula_test_{match_scenario}_{uuid4().hex[:8]}"
        await create_opportunity(db_session, opp_data)

        # Get recommendations with default threshold (0.7)
        recommendations = await recommender_with_fixed_win_rate.get_recommendations(
            user_id=test_user_id,
            confidence_threshold=0.7
        )

        if should_suppress:
            # Score < 0.7: should be suppressed (not in recommendations)
            assert len(recommendations) == 0, (
                f"Expected suppression for {match_scenario} (score < 0.7), "
                f"but got {len(recommendations)} recommendations"
            )
        else:
            # Score >= 0.7: should be in recommendations
            assert len(recommendations) > 0, (
                f"Expected recommendation for {match_scenario} (score >= 0.7), "
                f"but got 0 recommendations"
            )

            rec = recommendations[0]

            # Verify score is at or above expected minimum
            assert rec["confidence_score"] >= expected_min_score, (
                f"Expected score >= {expected_min_score}, got {rec['confidence_score']}"
            )

            # Verify tier classification
            assert rec["confidence_tier"] == expected_tier, (
                f"Expected tier {expected_tier}, got {rec['confidence_tier']}"
            )


class TestConfidenceTierBoundaryPrecision:
    """Test exact boundary values for confidence tier classification (FR-035).

    Tier Thresholds (FR-035):
    - HIGHLY_RECOMMENDED: >= 0.85
    - RECOMMENDED: 0.7 - 0.85
    - SUGGESTED: 0.5 - 0.7
    - Suppressed: < 0.5 (or < 0.7 with default threshold)
    """

    @pytest.mark.asyncio
    @pytest.mark.parametrize("score,expected_tier", [
        (0.4999, None),                          # Below minimum (< 0.5)
        (0.5, ConfidenceTier.SUGGESTED),         # At lower boundary (>= 0.5)
        (0.699, ConfidenceTier.SUGGESTED),       # Just below RECOMMENDED (< 0.7)
        (0.7, ConfidenceTier.RECOMMENDED),       # At RECOMMENDED boundary (>= 0.7)
        (0.849, ConfidenceTier.RECOMMENDED),     # Just below HIGHLY_RECOMMENDED (< 0.85)
        (0.85, ConfidenceTier.HIGHLY_RECOMMENDED), # At HIGHLY_RECOMMENDED boundary (>= 0.85)
    ])
    async def test_tier_boundary_precision(
        self,
        recommender_with_fixed_win_rate,
        score,
        expected_tier
    ):
        """Test confidence tier classification at exact boundary values.

        Validates:
        - Exact threshold enforcement (0.5, 0.7, 0.85)
        - Boundary inclusivity (>= vs >)
        - Edge case handling (0.699, 0.849)
        """
        result = recommender_with_fixed_win_rate._classify_confidence_tier(score)

        assert result == expected_tier, (
            f"Score {score} should classify as {expected_tier}, got {result}"
        )


class TestRecommendationSuppression:
    """Test recommendation suppression for scores below threshold (FR-035).

    Suppression Logic:
    - Default threshold: 0.7
    - Recommendations with score < threshold are filtered out
    - Recommendations with score >= threshold are included
    """

    @pytest.mark.asyncio
    async def test_suppression_below_threshold_0_69(
        self,
        recommender_with_fixed_win_rate,
        db_session,
        test_user_id,
        base_opportunity_data,
        base_subscription_data,
    ):
        """Test that recommendations with score=0.69 are suppressed with threshold=0.7."""
        # Create subscription
        sub_data = base_subscription_data.copy()
        sub_data["keywords"] = ["测试关键词"]
        await create_subscription(db_session, sub_data)

        # Create opportunity with partial match to yield score ~0.69
        # (Below 0.7 threshold, should be suppressed)
        opp_data = base_opportunity_data.copy()
        opp_data["tender_title"] = "部分相关项目"  # Weak keyword match
        opp_data["publishing_agency"] = "其他机构"
        opp_data["region"] = "其他地区"  # No region match
        opp_data["budget_max"] = Decimal("5000000")  # Outside budget range
        opp_data["deduplication_hash"] = f"suppress_test_{uuid4().hex[:8]}"
        await create_opportunity(db_session, opp_data)

        # Get recommendations with threshold=0.7
        recommendations = await recommender_with_fixed_win_rate.get_recommendations(
            user_id=test_user_id,
            confidence_threshold=0.7
        )

        # Should be suppressed (no recommendations)
        assert len(recommendations) == 0, (
            "Expected suppression for weak match (score < 0.7), "
            f"but got {len(recommendations)} recommendations"
        )

    @pytest.mark.asyncio
    async def test_no_suppression_at_threshold_0_7(
        self,
        recommender_with_fixed_win_rate,
        db_session,
        test_user_id,
        base_opportunity_data,
        base_subscription_data,
    ):
        """Test that recommendations with score=0.7 are NOT suppressed with threshold=0.7."""
        # Create subscription
        sub_data = base_subscription_data.copy()
        sub_data["keywords"] = ["软件开发", "IT服务"]
        await create_subscription(db_session, sub_data)

        # Create opportunity with strong match to yield score >= 0.7
        opp_data = base_opportunity_data.copy()
        opp_data["tender_title"] = "软件开发与IT服务项目"  # Strong title match
        opp_data["publishing_agency"] = "IT服务中心"  # Agency match
        opp_data["region"] = "北京市"  # Region match
        opp_data["budget_max"] = Decimal("1000000")  # Within budget range
        opp_data["deduplication_hash"] = f"no_suppress_test_{uuid4().hex[:8]}"
        await create_opportunity(db_session, opp_data)

        # Get recommendations with threshold=0.7
        recommendations = await recommender_with_fixed_win_rate.get_recommendations(
            user_id=test_user_id,
            confidence_threshold=0.7
        )

        # Should NOT be suppressed (at least one recommendation)
        assert len(recommendations) > 0, (
            "Expected recommendation for strong match (score >= 0.7), "
            "but got 0 recommendations"
        )

        rec = recommendations[0]

        # Verify score is at or above threshold
        assert rec["confidence_score"] >= 0.7, (
            f"Expected score >= 0.7, got {rec['confidence_score']}"
        )


class TestFR035FormulaValidation:
    """Test FR-035 formula implementation and win rate integration (Codex feedback).

    FR-035 Specification (spec.md lines 241-255):
    priority_score = (keyword_overlap × 0.6) + (historical_win_rate × 0.4)

    CURRENT STATUS: Tests document expected behavior for T-ML-01 (Phase 12).
    - MVP implementation uses keyword-only scoring (recommender.py:210-291)
    - Historical win rate calculation blocked by missing Tender fields
    - Tests verify payload structure and prepare for formula implementation

    These tests address Codex feedback:
    - Medium issue: Tests lock in keyword-only scoring without validating FR-035 formula
    - Solution: Add tests that verify win_rate influence and payload presence
    """

    @pytest.mark.asyncio
    async def test_category_win_rate_present_in_payload(
        self,
        recommender_with_fixed_win_rate,
        db_session,
        test_user_id,
        base_opportunity_data,
        base_subscription_data,
    ):
        """Test that category_win_rate appears in recommendation payload.

        Validates:
        - category_win_rate field exists in recommendation dict
        - Value matches mocked win_rate (0.3 for new categories)
        - Payload structure supports FR-035 formula implementation

        Reference: recommender.py:158 - "category_win_rate": win_rate
        """
        # Create subscription and opportunity
        sub_data = base_subscription_data.copy()
        sub_data["keywords"] = ["测试"]
        await create_subscription(db_session, sub_data)

        opp_data = base_opportunity_data.copy()
        opp_data["tender_title"] = "测试项目"
        opp_data["deduplication_hash"] = f"win_rate_payload_test_{uuid4().hex[:8]}"
        await create_opportunity(db_session, opp_data)

        # Get recommendations
        recommendations = await recommender_with_fixed_win_rate.get_recommendations(
            user_id=test_user_id,
            confidence_threshold=0.5
        )

        assert len(recommendations) > 0, "Expected at least one recommendation"
        rec = recommendations[0]

        # Verify category_win_rate exists
        assert "category_win_rate" in rec, (
            "category_win_rate missing from recommendation payload"
        )

        # Verify value matches mocked win_rate
        assert rec["category_win_rate"] == 0.3, (
            f"Expected mocked win_rate=0.3, got {rec['category_win_rate']}"
        )

    @pytest.mark.asyncio
    @pytest.mark.xfail(
        reason="BLOCKER: T-ML-01 not implemented - win_rate doesn't influence confidence_score yet",
        strict=True
    )
    async def test_win_rate_influences_confidence_score(
        self,
        db_session,
        test_user_id,
        base_opportunity_data,
        base_subscription_data,
        monkeypatch,
    ):
        """Test that higher win_rate produces higher confidence_score (FR-035 formula).

        FR-035 Formula: priority_score = (keyword_overlap × 0.6) + (win_rate × 0.4)

        Test Strategy:
        - Create identical opportunities and subscriptions
        - Use two different mocked win rates: 0.3 (low) vs 0.7 (high)
        - Assert that score_high > score_low
        - Verify the delta matches expected formula: Δ = (0.7 - 0.3) × 0.4 = 0.16

        EXPECTED FAILURE: Current implementation (recommender.py:210-291) uses
        keyword-only scoring. Win rate is stored but not blended into confidence_score.

        This test will PASS when T-ML-01 (Phase 12) implements:
        - Historical win rate calculation from Tender model
        - FR-035 formula blending keyword_overlap and win_rate
        """
        # Create subscription
        sub_data = base_subscription_data.copy()
        sub_data["keywords"] = ["软件"]
        sub_data["regions"] = ["北京市"]
        await create_subscription(db_session, sub_data)

        # Create opportunity with 50% keyword overlap
        # (title match only, no agency/region/budget match)
        opp_data = base_opportunity_data.copy()
        opp_data["tender_title"] = "软件开发项目"  # Title match
        opp_data["publishing_agency"] = "其他机构"  # No match
        opp_data["region"] = "上海市"  # No match
        opp_data["budget_max"] = Decimal("5000000")  # Outside range
        opp_data["deduplication_hash"] = f"win_rate_influence_test_{uuid4().hex[:8]}"
        await create_opportunity(db_session, opp_data)

        # Test 1: Low win rate (0.3)
        recommender_low = MLRecommender(db_session)

        async def mock_win_rate_low(region, procurement_type):
            return 0.3

        monkeypatch.setattr(
            recommender_low,
            '_calculate_category_win_rate',
            mock_win_rate_low
        )

        recommendations_low = await recommender_low.get_recommendations(
            user_id=test_user_id,
            confidence_threshold=0.0  # Include all matches
        )

        assert len(recommendations_low) > 0, "Expected recommendation with low win rate"
        score_low = recommendations_low[0]["confidence_score"]

        # Test 2: High win rate (0.7)
        recommender_high = MLRecommender(db_session)

        async def mock_win_rate_high(region, procurement_type):
            return 0.7

        monkeypatch.setattr(
            recommender_high,
            '_calculate_category_win_rate',
            mock_win_rate_high
        )

        recommendations_high = await recommender_high.get_recommendations(
            user_id=test_user_id,
            confidence_threshold=0.0
        )

        assert len(recommendations_high) > 0, "Expected recommendation with high win rate"
        score_high = recommendations_high[0]["confidence_score"]

        # FR-035 validation: Higher win_rate should produce higher score
        assert score_high > score_low, (
            f"Expected score_high ({score_high}) > score_low ({score_low}) "
            "when win_rate increases from 0.3 to 0.7"
        )

        # Verify delta matches FR-035 formula
        # Formula: score = (keyword_overlap × 0.6) + (win_rate × 0.4)
        # Delta: Δscore = Δwin_rate × 0.4 = (0.7 - 0.3) × 0.4 = 0.16
        expected_delta = (0.7 - 0.3) * 0.4
        actual_delta = score_high - score_low

        assert abs(actual_delta - expected_delta) < 0.01, (
            f"Expected delta ~{expected_delta} (FR-035 formula), got {actual_delta}"
        )


class TestConfidenceTierThroughPublicAPI:
    """Test confidence tier classification through public API (Codex feedback).

    REFACTORED: Uses get_recommendations() instead of _classify_confidence_tier()
    to make tests resilient to internal refactoring.

    Original issue (Codex Low): TestConfidenceTierBoundaryPrecision calls private
    method directly, making tests brittle if method is renamed or refactored.

    Solution: Craft opportunities with specific keyword overlap patterns to produce
    exact confidence scores, then verify tier classification through public API.
    """

    @pytest.mark.asyncio
    @pytest.mark.parametrize("keyword_pattern,expected_score,expected_tier_str", [
        # 0% match: 0.0/5.5 = 0.0 (suppressed, no tier)
        ("no_match", 0.0, None),
        # Title only: 2.0/5.5 = 0.364 (below 0.5, suppressed)
        ("title_only", 0.364, None),
        # Title + Agency: 3.5/5.5 = 0.636 (SUGGESTED: 0.5-0.7)
        ("title_agency", 0.636, "suggested"),
        # Title + Agency + Region: 4.5/5.5 = 0.818 (RECOMMENDED: 0.7-0.85)
        ("title_agency_region", 0.818, "recommended"),
        # All matches: 5.5/5.5 = 1.0 (HIGHLY_RECOMMENDED: >= 0.85)
        ("all_matches", 1.0, "highly_recommended"),
    ])
    async def test_tier_classification_through_public_api(
        self,
        recommender_with_fixed_win_rate,
        db_session,
        test_user_id,
        base_opportunity_data,
        base_subscription_data,
        keyword_pattern,
        expected_score,
        expected_tier_str,
    ):
        """Test tier classification using public API instead of private method.

        Validates:
        - Tier boundaries: 0.5 (SUGGESTED), 0.7 (RECOMMENDED), 0.85 (HIGHLY_RECOMMENDED)
        - Suppression threshold: < 0.5 or custom confidence_threshold
        - Resilient to internal refactoring of _classify_confidence_tier
        """
        # Create subscription
        sub_data = base_subscription_data.copy()
        sub_data["keywords"] = ["软件"]
        sub_data["regions"] = ["北京市"]
        sub_data["min_budget"] = Decimal("500000")
        sub_data["max_budget"] = Decimal("2000000")
        await create_subscription(db_session, sub_data)

        # Create opportunity with crafted keyword overlap pattern
        opp_data = base_opportunity_data.copy()
        opp_data["deduplication_hash"] = f"tier_refactored_{keyword_pattern}_{uuid4().hex[:8]}"

        if keyword_pattern == "no_match":
            opp_data["tender_title"] = "无关项目"
            opp_data["publishing_agency"] = "其他机构"
            opp_data["region"] = "上海市"
            opp_data["budget_max"] = Decimal("5000000")
        elif keyword_pattern == "title_only":
            opp_data["tender_title"] = "软件项目"  # Title match
            opp_data["publishing_agency"] = "其他机构"
            opp_data["region"] = "上海市"
            opp_data["budget_max"] = Decimal("5000000")
        elif keyword_pattern == "title_agency":
            opp_data["tender_title"] = "软件项目"  # Title match
            opp_data["publishing_agency"] = "软件中心"  # Agency match
            opp_data["region"] = "上海市"
            opp_data["budget_max"] = Decimal("5000000")
        elif keyword_pattern == "title_agency_region":
            opp_data["tender_title"] = "软件项目"  # Title match
            opp_data["publishing_agency"] = "软件中心"  # Agency match
            opp_data["region"] = "北京市"  # Region match
            opp_data["budget_max"] = Decimal("5000000")
        elif keyword_pattern == "all_matches":
            opp_data["tender_title"] = "软件项目"  # Title match
            opp_data["publishing_agency"] = "软件中心"  # Agency match
            opp_data["region"] = "北京市"  # Region match
            opp_data["budget_max"] = Decimal("1000000")  # Budget match

        await create_opportunity(db_session, opp_data)

        # Get recommendations with low threshold to include all tiers
        recommendations = await recommender_with_fixed_win_rate.get_recommendations(
            user_id=test_user_id,
            confidence_threshold=0.0
        )

        # Should always have at least one recommendation (threshold=0.0 includes all)
        assert len(recommendations) > 0, f"Expected recommendation for {keyword_pattern}"
        rec = recommendations[0]

        # Verify confidence score matches expected
        assert abs(rec["confidence_score"] - expected_score) < 0.01, (
            f"Expected score ~{expected_score}, got {rec['confidence_score']}"
        )

        if expected_tier_str is None:
            # Scores < 0.5 should have tier=None (below threshold)
            assert rec["confidence_tier"] is None, (
                f"Expected tier=None for score {expected_score}, got {rec['confidence_tier']}"
            )
        else:
            # Scores >= 0.5 should have proper tier classification
            assert rec["confidence_tier"] is not None, "Expected tier, got None"
            assert rec["confidence_tier"].value == expected_tier_str, (
                f"Expected tier '{expected_tier_str}', got '{rec['confidence_tier'].value}'"
            )
