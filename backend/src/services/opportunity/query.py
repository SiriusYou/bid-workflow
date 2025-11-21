"""Opportunity query service with full-text search support.

User Story 5: View Opportunity Dashboard (Priority: P2)

Service responsibilities (per T082):
- List opportunities with pagination
- Full-text search with Chinese keyword support (PostgreSQL GIN index)
- Multi-filter queries (platform, status, budget range, date range)
- Performance optimization (<200ms API response per constitution)

Performance optimizations (T132):
- Optimized COUNT query (no subquery)
- Redis caching for individual opportunity lookups (5min TTL)
- Increased connection pool size (20 base + 30 overflow)
- JIT disabled for faster simple queries
"""

from datetime import date
from typing import Optional, Tuple, List
from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.opportunity import Opportunity
from src.api.schemas.opportunity import OpportunityFilters
from src.cache import cache, CacheManager


class OpportunityQueryService:
    """Service for querying and searching opportunities."""

    def __init__(self, db_session: AsyncSession):
        """Initialize service with database session.

        Args:
            db_session: SQLAlchemy async session
        """
        self.db = db_session

    async def list_opportunities(
        self, filters: OpportunityFilters
    ) -> Tuple[List[Opportunity], int]:
        """List opportunities with optional filters and pagination.

        Implements:
        - FR-019: Full-text search with Chinese keyword support using GIN index
        - FR-020: Multi-filter support with AND logic
        - SC-005: <500ms search performance target

        Args:
            filters: Query filters including keyword, platform, status, budget, date, pagination

        Returns:
            Tuple of (opportunities list, total count)
            - opportunities: List of Opportunity models matching filters
            - total: Total count of matching results (for pagination metadata)

        Performance:
        - Uses GIN index for Chinese full-text search
        - Query optimizations for <200ms response time (constitution requirement)
        """
        # Build base query
        query = select(Opportunity)
        conditions = []

        # T132a: FR-026 retention policy - exclude archived opportunities by default
        if not filters.include_archived:
            conditions.append(Opportunity.status != "archived")

        # Apply filters
        if filters.keyword:
            # For Chinese text, use pattern matching (ILIKE) which works better than full-text search
            # Chinese doesn't tokenize well with PostgreSQL's text search configurations
            # Use ILIKE for case-insensitive substring matching (FR-019)
            # SQLAlchemy properly escapes string concatenation, preventing SQL injection
            keyword_search = or_(
                Opportunity.tender_title.ilike("%" + filters.keyword + "%"),
                Opportunity.publishing_agency.ilike("%" + filters.keyword + "%"),
            )
            conditions.append(keyword_search)

        if filters.platform:
            conditions.append(Opportunity.source_platform == filters.platform)

        if filters.status:
            conditions.append(Opportunity.status == filters.status)

        # T090b: Validation status filter (FR-031)
        # Independent filter from status - allows filtering by validation success/failure
        if filters.validation_status:
            if filters.validation_status == "valid":
                # "Valid" means status != validation_failed
                conditions.append(Opportunity.status != "validation_failed")
            elif filters.validation_status == "failed":
                # "Failed" means status = validation_failed
                conditions.append(Opportunity.status == "validation_failed")

        # Budget range filter (FR-020)
        # Match opportunities where their budget range overlaps with filter range
        # For ranges to overlap: opp_max > filter_min AND opp_min < filter_max
        if filters.budget_min is not None or filters.budget_max is not None:
            budget_conditions = []

            # Exclude opportunities without budget information
            budget_conditions.append(Opportunity.budget_min.isnot(None))

            # Apply range overlap filters (strict overlap, not just touching)
            if filters.budget_min is not None:
                # Opportunity's max budget must be > filter's min budget (not just >=)
                budget_conditions.append(Opportunity.budget_max > filters.budget_min)

            if filters.budget_max is not None:
                # Opportunity's min budget must be < filter's max budget (not just <=)
                budget_conditions.append(Opportunity.budget_min < filters.budget_max)

            conditions.append(and_(*budget_conditions))

        # Date range filter (FR-020)
        if filters.date_from or filters.date_to:
            if filters.date_from:
                date_from = date.fromisoformat(filters.date_from)
                # Inclusive: publication_date >= date_from (start of day)
                conditions.append(func.date(Opportunity.publication_date) >= date_from)

            if filters.date_to:
                date_to = date.fromisoformat(filters.date_to)
                # Inclusive: publication_date <= date_to (end of day)
                conditions.append(func.date(Opportunity.publication_date) <= date_to)

        # Apply all conditions with AND logic
        if conditions:
            query = query.where(and_(*conditions))

        # Calculate total count (before pagination)
        # Optimized: Use count() directly on the model with same conditions
        # instead of creating a subquery (avoids expensive subquery materialization)
        count_query = select(func.count(Opportunity.id)).where(and_(*conditions)) if conditions else select(func.count(Opportunity.id))
        result = await self.db.execute(count_query)
        total = result.scalar() or 0

        # Apply ordering
        # When keyword search is used, order by relevance (match_score DESC) then date
        # Otherwise, order by publication_date DESC only
        if filters.keyword:
            query = query.order_by(
                Opportunity.match_score.desc().nulls_last(),
                Opportunity.publication_date.desc(),
            )
        else:
            query = query.order_by(Opportunity.publication_date.desc())

        # Apply pagination
        offset = (filters.page - 1) * filters.limit
        query = query.offset(offset).limit(filters.limit)

        # Execute query
        result = await self.db.execute(query)
        opportunities = list(result.scalars().all())

        return opportunities, total

    async def get_opportunity_by_id(self, opportunity_id: str) -> Optional[Opportunity]:
        """Get opportunity by ID with caching.

        Args:
            opportunity_id: UUID string of opportunity

        Returns:
            Opportunity model if found, None otherwise

        Performance:
            - Results cached for 5 minutes (CacheManager.TTL_SHORT)
            - Cache key: "opportunity:by_id:{id}"
        """
        # Try cache first
        cache_key = f"opportunity:by_id:{opportunity_id}"
        cached_data = await cache.get(cache_key)

        if cached_data is not None:
            # Reconstruct Opportunity object from cached dict
            # Note: This is a simple dict, not a full SQLAlchemy model
            # For full model with relationships, skip cache or use more complex serialization
            return Opportunity(**cached_data) if cached_data else None

        # Query database
        query = select(Opportunity).where(Opportunity.id == opportunity_id)
        result = await self.db.execute(query)
        opportunity = result.scalar_one_or_none()

        # Cache result (serialize model to dict)
        if opportunity:
            # Convert SQLAlchemy model to dict for caching
            # CRITICAL: Must include ALL fields to maintain parity with OpportunityDetail schema
            opp_dict = {
                "id": str(opportunity.id),
                "source_platform": opportunity.source_platform,
                "tender_title": opportunity.tender_title,
                "publishing_agency": opportunity.publishing_agency,
                "budget_min": float(opportunity.budget_min) if opportunity.budget_min else None,
                "budget_max": float(opportunity.budget_max) if opportunity.budget_max else None,
                "budget_currency": opportunity.budget_currency,
                "publication_date": opportunity.publication_date.isoformat(),
                "deadline": opportunity.deadline.isoformat() if opportunity.deadline else None,
                "opportunity_url": opportunity.opportunity_url,
                "procurement_category": opportunity.procurement_category,
                "region": opportunity.region,
                "match_score": float(opportunity.match_score) if opportunity.match_score else None,
                "status": opportunity.status,
                "validation_errors": opportunity.validation_errors,
                "deduplication_hash": opportunity.deduplication_hash,
                "converted_to_tender_id": opportunity.converted_to_tender_id,
                "created_at": opportunity.created_at.isoformat(),
                "updated_at": opportunity.updated_at.isoformat(),
                # FIXED: Include raw_content (was missing, causing data loss on cache hits)
                "raw_content": opportunity.raw_content,
                # NOTE: bidding_stage is not in Opportunity model, only in OpportunityDetail schema
                # It should be added to model if needed, or removed from schema
            }
            await cache.set(cache_key, opp_dict, ttl=CacheManager.TTL_SHORT)

        return opportunity

    async def get_validation_errors(self, opportunity_id: str) -> Optional[List[str]]:
        """Get validation errors for opportunity.

        Args:
            opportunity_id: UUID string of opportunity

        Returns:
            List of validation error codes if opportunity exists, None if not found
            Empty list if opportunity has no validation errors
        """
        query = select(Opportunity.validation_errors).where(
            Opportunity.id == opportunity_id
        )
        result = await self.db.execute(query)
        validation_errors = result.scalar_one_or_none()

        if validation_errors is None:
            # Opportunity not found (scalar_one_or_none returns None)
            # Need to distinguish from "opportunity exists but has null validation_errors"
            # Check if opportunity exists
            exists_query = select(func.count()).where(Opportunity.id == opportunity_id)
            exists_result = await self.db.execute(exists_query)
            count = exists_result.scalar()

            if count == 0:
                return None  # Opportunity doesn't exist

            # Opportunity exists but validation_errors is NULL
            return []

        return validation_errors if validation_errors else []
