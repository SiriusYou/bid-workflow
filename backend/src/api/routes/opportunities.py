"""Opportunity API routes.

User Story 5: View Opportunity Dashboard (Priority: P2)

Endpoints implemented (per T083):
- GET /v1/opportunities - List opportunities with search/filters
- GET /v1/opportunities/{id} - Get opportunity detail
- GET /v1/opportunities/{id}/validation-errors - Get validation errors
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.database import get_db
from src.services.opportunity.query import OpportunityQueryService
from src.auth.permissions import require_bid_manager, require_permission, Permission
from src.auth.middleware import TokenData
from src.api.schemas.opportunity import (
    OpportunityListResponse,
    OpportunityDetail,
    OpportunitySummary,
    ValidationErrorsResponse,
    PaginationMeta,
    OpportunityFilters,
    ConversionRequest,
    ConversionResponse,
    RollbackRequest,
    RollbackResponse,
)

router = APIRouter(prefix="/v1/opportunities", tags=["opportunities"])


def get_opportunity_service(
    db: AsyncSession = Depends(get_db),
) -> OpportunityQueryService:
    """Dependency injection for OpportunityQueryService."""
    return OpportunityQueryService(db)


@router.get("", response_model=OpportunityListResponse)
async def list_opportunities(
    # Search
    keyword: Annotated[
        str | None, Query(description="Full-text search keyword (Chinese supported)")
    ] = None,
    # Categorical filters
    platform: Annotated[
        str | None,
        Query(description="Source platform filter (ccgp_central, shanghai_zfcg, etc.)"),
    ] = None,
    status: Annotated[
        str | None,
        Query(
            description="Opportunity status filter (active, inactive, converted, validation_failed)"
        ),
    ] = None,
    # T090b: Validation status filter (FR-031)
    validation_status: Annotated[
        str | None,
        Query(
            description="Validation status filter: 'valid' (status != validation_failed) or 'failed' (status = validation_failed)"
        ),
    ] = None,
    # Budget range filter
    budget_min: Annotated[
        float | None, Query(description="Minimum budget threshold (inclusive, CNY)")
    ] = None,
    budget_max: Annotated[
        float | None, Query(description="Maximum budget threshold (inclusive, CNY)")
    ] = None,
    # Date range filter
    date_from: Annotated[
        str | None,
        Query(description="Publication date range start (ISO 8601 date, inclusive)"),
    ] = None,
    date_to: Annotated[
        str | None,
        Query(description="Publication date range end (ISO 8601 date, inclusive)"),
    ] = None,
    # Pagination
    page: Annotated[int, Query(ge=1, description="Page number (1-indexed)")] = 1,
    limit: Annotated[
        int,
        Query(ge=1, le=100, description="Results per page (max 100 per constitution)"),
    ] = 20,
    # Dependencies
    service: OpportunityQueryService = Depends(get_opportunity_service),
    current_user: TokenData = Depends(
        require_permission(Permission.READ_OPPORTUNITIES)
    ),
) -> OpportunityListResponse:
    """List opportunities with optional search and filters.

    Supports (FR-019, FR-020):
    - Full-text Chinese keyword search in tender_title and publishing_agency
    - Platform filtering (ccgp_central, shanghai_zfcg, guangdong_zfcg, beijing_ggzy)
    - Status filtering (active, inactive, converted, validation_failed)
    - Budget range filtering (overlap matching)
    - Date range filtering (publication_date)
    - Pagination with metadata

    Performance targets:
    - <200ms API response time (constitution requirement)
    - <500ms search response time (SC-005)

    Returns:
        OpportunityListResponse with items and pagination metadata
    """
    # Build filters object with validation error handling
    try:
        filters = OpportunityFilters(
            keyword=keyword,
            platform=platform,
            status=status,
            validation_status=validation_status,  # T090b: FR-031
            budget_min=budget_min,
            budget_max=budget_max,
            date_from=date_from,
            date_to=date_to,
            page=page,
            limit=limit,
        )
    except ValidationError as e:
        # Convert Pydantic ValidationError to FastAPI RequestValidationError
        # This ensures proper HTTP 422 response with standard FastAPI format
        raise RequestValidationError(errors=e.errors())

    # Query service
    opportunities, total = await service.list_opportunities(filters)

    # Build response
    items = [OpportunitySummary.model_validate(opp) for opp in opportunities]
    meta = PaginationMeta(total=total, page=page, limit=limit)

    return OpportunityListResponse(items=items, meta=meta)


@router.get("/{opportunity_id}", response_model=OpportunityDetail)
async def get_opportunity_detail(
    opportunity_id: UUID,
    service: OpportunityQueryService = Depends(get_opportunity_service),
    current_user: TokenData = Depends(
        require_permission(Permission.READ_OPPORTUNITIES)
    ),
) -> OpportunityDetail:
    """Get opportunity detail by ID.

    Args:
        opportunity_id: UUID of opportunity

    Returns:
        OpportunityDetail with full opportunity information

    Raises:
        404: Opportunity not found
    """
    opportunity = await service.get_opportunity_by_id(str(opportunity_id))

    if opportunity is None:
        raise HTTPException(
            status_code=404,
            detail=f"Opportunity {opportunity_id} not found",
        )

    return OpportunityDetail.model_validate(opportunity)


@router.get(
    "/{opportunity_id}/validation-errors", response_model=ValidationErrorsResponse
)
async def get_validation_errors(
    opportunity_id: UUID,
    service: OpportunityQueryService = Depends(get_opportunity_service),
    current_user: TokenData = Depends(
        require_permission(Permission.READ_OPPORTUNITIES)
    ),
) -> ValidationErrorsResponse:
    """Get validation errors for opportunity.

    Returns validation error codes for opportunities with status=validation_failed.
    Returns empty list for opportunities with no validation errors.

    Args:
        opportunity_id: UUID of opportunity

    Returns:
        ValidationErrorsResponse with list of error codes (or null)

    Raises:
        404: Opportunity not found
    """
    validation_errors = await service.get_validation_errors(str(opportunity_id))

    if validation_errors is None:
        raise HTTPException(
            status_code=404,
            detail=f"Opportunity {opportunity_id} not found",
        )

    return ValidationErrorsResponse(validation_errors=validation_errors)


@router.post(
    "/{opportunity_id}/convert", response_model=ConversionResponse, status_code=201
)
async def convert_opportunity(
    opportunity_id: UUID,
    request: ConversionRequest,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_bid_manager),  # FR-022: BidManager role required
) -> ConversionResponse:
    """Convert opportunity to bid project (FR-022, FR-023, FR-024).

    Requires BidManager or Admin role for conversion authorization.
    """
    from src.services.opportunity.converter import (
        convert_opportunity_to_tender,
        DuplicateConversionError,
        InvalidStatusError,
    )

    try:
        # T100: Pass actor information for audit logging (FR-025)
        actor = f"user:{current_user.username}"  # Format: user:email or user:username
        result = await convert_opportunity_to_tender(
            opportunity_id, db, project_name=request.project_name, actor=actor
        )
        return ConversionResponse(**result)
    except ValueError:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    except DuplicateConversionError as e:
        raise HTTPException(
            status_code=409,
            detail={
                "detail": "Opportunity already converted",
                "existing_tender_id": e.existing_tender_id,
            },
        )
    except InvalidStatusError as e:
        detail = {
            "detail": f"Cannot convert opportunity with status: {e.status}",
            "validation_errors": e.validation_errors,
        }
        raise HTTPException(status_code=400, detail=detail)


@router.post("/bid-projects/{tender_id}/rollback", response_model=RollbackResponse)
async def rollback_conversion(
    tender_id: int,
    request: RollbackRequest,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_bid_manager),  # FR-026: BidManager or Admin role required
) -> RollbackResponse:
    """Rollback opportunity conversion with audit trail preservation (FR-026).

    Implements FR-026 requirements:
    - Soft delete bid_project (set deleted_at, preserve audit trail)
    - Restore opportunity status → "active"
    - Preserve notifications + audit_log
    - Write rollback audit_log entry with actor, timestamp, reason
    - Rollback completes <3s (p95)
    - Operation is idempotent (safe to retry)

    Requires BidManager or Admin role for rollback authorization.

    Args:
        tender_id: Tender/bid project ID to rollback
        request: RollbackRequest with rollback_reason

    Returns:
        RollbackResponse with rollback details

    Raises:
        404: Tender or source opportunity not found
        400: Tender missing conversion_source_id (cannot rollback)
        409: Tender status prevents rollback (project in progress)
    """
    from src.services.opportunity.converter import (
        rollback_conversion as rollback_conversion_service,
        RollbackError,
    )
    from src.models.tender import Tender
    from sqlalchemy import select

    # Validate tender exists and check status constraint (FR-026: only 'active' status can be rolled back)
    # NOTE: Task T100E requires "Return 409 Conflict if project status ≠ 'screening'"
    # "screening" maps to "active" status in the Tender model (initial phase before documentation/budgeting/review)
    stmt = select(Tender).where(Tender.id == tender_id)
    result = await db.execute(stmt)
    tender = result.scalar_one_or_none()

    if not tender:
        raise HTTPException(status_code=404, detail=f"Tender {tender_id} not found")

    # FR-026 status constraint: Only tenders in 'active' phase can be rolled back
    # Prevents rollback of projects that have progressed beyond initial screening to irreversible stages
    # (documentation, budgeting, review, submission)
    if tender.status != "active" and tender.deleted_at is None:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot rollback tender with status '{tender.status}'. Only tenders in 'active' phase can be rolled back. Projects that have progressed to '{tender.status}' cannot be undone.",
        )

    try:
        # T100E: Pass actor information for audit logging
        actor = f"user:{current_user.username}"  # Format: user:email or user:username
        result = await rollback_conversion_service(
            tender_id=tender_id,
            db=db,
            rollback_reason=request.rollback_reason,
            actor=actor,
        )
        return RollbackResponse(**result)
    except ValueError as e:
        # Tender or opportunity not found
        raise HTTPException(status_code=404, detail=str(e))
    except RollbackError as e:
        # Missing conversion_source_id or other rollback-specific errors
        raise HTTPException(status_code=400, detail=str(e))
