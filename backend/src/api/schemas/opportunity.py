"""Pydantic schemas for Opportunity API endpoints.

User Story 5: View Opportunity Dashboard (Priority: P2)

Schemas defined (per T081):
- OpportunitySummary: List view response with essential fields
- OpportunityDetail: Full detail view response with all fields
- OpportunityFilters: Query parameters for search and filtering
- PaginationMeta: Pagination metadata structure
- OpportunityListResponse: Paginated list response wrapper
- ValidationErrorsResponse: Validation errors response
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator


# Enums for validation (matching database constraints)
VALID_PLATFORMS = {"ccgp_central", "shanghai_zfcg", "guangdong_zfcg", "beijing_ggzy"}
VALID_STATUSES = {"active", "inactive", "converted", "validation_failed", "archived"}


class OpportunitySummary(BaseModel):
    """Summary view of opportunity for list display.

    Used in: GET /v1/opportunities (list view)

    Fields included:
    - Basic identification (id, source_platform)
    - Display fields (tender_title, publishing_agency)
    - Key metadata (publication_date, budget_min/max, status)
    - Match relevance (match_score for search results)
    - Conversion tracking (converted_to_tender_id) for T099
    - Extended metadata for ConversionModal (T098)
    """

    id: UUID = Field(..., description="Unique opportunity identifier")
    source_platform: str = Field(
        ..., description="Source platform (ccgp_central, shanghai_zfcg, etc.)"
    )
    tender_title: str = Field(..., description="Tender title (Chinese)")
    publishing_agency: Optional[str] = Field(None, description="Publishing agency name")
    publication_date: datetime = Field(..., description="Publication timestamp (UTC)")
    budget_min: Optional[float] = Field(None, description="Minimum budget (CNY)")
    budget_max: Optional[float] = Field(None, description="Maximum budget (CNY)")
    budget_currency: str = Field(default="CNY", description="Budget currency code")
    status: str = Field(
        ...,
        description="Opportunity status (active, inactive, converted, validation_failed)",
    )
    match_score: Optional[float] = Field(
        None, description="Relevance score for search results (0.0-1.0)"
    )
    # T099: Conversion tracking - link to created tender
    converted_to_tender_id: Optional[int] = Field(
        None, description="ID of tender created from this opportunity (if converted)"
    )
    # T098: Extended metadata for ConversionModal preview
    procurement_category: Optional[str] = Field(
        None, description="Procurement category"
    )
    region: Optional[str] = Field(None, description="Geographic region")
    deadline: Optional[datetime] = Field(None, description="Submission deadline (UTC)")
    opportunity_url: Optional[str] = Field(None, description="Source platform URL")

    model_config = ConfigDict(from_attributes=True)  # SQLAlchemy 2.0 compatibility


class OpportunityDetail(BaseModel):
    """Detailed view of opportunity.

    Used in: GET /v1/opportunities/{id} (detail view)

    Includes all fields from OpportunitySummary plus:
    - Full metadata (opportunity_url, deduplication_hash)
    - Deadline and bidding info
    - Validation details
    - Raw content JSONB
    """

    id: UUID
    source_platform: str
    tender_title: str
    publishing_agency: Optional[str] = None
    publication_date: datetime
    opportunity_url: str = Field(..., description="Source URL for opportunity")
    deduplication_hash: str = Field(..., description="Deduplication hash")

    # Budget fields
    budget_min: Optional[float] = None
    budget_max: Optional[float] = None
    budget_currency: str = "CNY"

    # Deadline and bidding
    deadline: Optional[datetime] = Field(None, description="Submission deadline (UTC)")
    bidding_stage: Optional[str] = Field(
        None, description="Bidding stage (招标/资格预审/etc.)"
    )

    # Status and validation
    status: str
    validation_errors: Optional[List[str]] = Field(
        None, description="Validation error codes if status=validation_failed"
    )

    # Matching and scoring
    match_score: Optional[float] = None

    # Raw content
    raw_content: Optional[Dict[str, Any]] = Field(
        None, description="Raw JSONB content from source platform"
    )

    # Timestamps
    created_at: datetime = Field(..., description="Record creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")

    model_config = ConfigDict(from_attributes=True)


class OpportunityFilters(BaseModel):
    """Query parameters for opportunity search and filtering.

    Used in: GET /v1/opportunities query parameters

    Supports (per FR-019, FR-020):
    - Full-text keyword search (Chinese)
    - Platform filter
    - Status filter
    - Budget range filter
    - Date range filter
    - Pagination
    """

    # Search
    keyword: Optional[str] = Field(
        None,
        max_length=200,
        description="Full-text search keyword (Chinese supported, max 200 chars)",
    )

    # Categorical filters
    platform: Optional[str] = Field(
        None, description="Source platform filter (ccgp_central, shanghai_zfcg, etc.)"
    )
    status: Optional[str] = Field(
        None,
        description="Opportunity status filter (active, inactive, converted, validation_failed)",
    )
    # T090b: Validation status filter (FR-031)
    validation_status: Optional[str] = Field(
        None,
        description="Validation status filter: 'valid' (status != validation_failed) or 'failed' (status = validation_failed)",
    )

    # Budget range filter
    budget_min: Optional[float] = Field(
        None, description="Minimum budget threshold (inclusive, CNY)"
    )
    budget_max: Optional[float] = Field(
        None, description="Maximum budget threshold (inclusive, CNY)"
    )

    # Date range filter
    date_from: Optional[str] = Field(
        None, description="Publication date range start (ISO 8601 date, inclusive)"
    )
    date_to: Optional[str] = Field(
        None, description="Publication date range end (ISO 8601 date, inclusive)"
    )

    # Pagination
    page: int = Field(default=1, ge=1, description="Page number (1-indexed)")
    limit: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Results per page (max 100 per constitution)",
    )

    # T132a: FR-026 retention policy - archived opportunity visibility
    include_archived: bool = Field(
        default=False,
        description="Include archived opportunities in results (admin only, default: false)",
    )

    @field_validator("keyword")
    @classmethod
    def validate_keyword(cls, v: Optional[str]) -> Optional[str]:
        """Validate and sanitize keyword input.

        Security measures:
        - Strip leading/trailing whitespace
        - Reject empty strings after stripping
        - Block common SQL injection patterns (though SQLAlchemy escapes properly)
        - Block wildcard-only searches that could cause DoS
        """
        if v is not None:
            # Strip whitespace
            v = v.strip()

            # Reject empty string after strip
            if not v:
                raise ValueError("Keyword cannot be empty or whitespace-only")

            # Block wildcard-only searches (%, _, *, ?)
            if all(c in "%_*?" for c in v):
                raise ValueError("Keyword cannot consist only of wildcard characters")

            # Block obvious SQL injection attempts (defense in depth)
            # Note: SQLAlchemy escapes properly, but this adds extra protection
            dangerous_patterns = ["--", ";", "/*", "*/", "xp_", "sp_"]
            v_lower = v.lower()
            for pattern in dangerous_patterns:
                if pattern in v_lower:
                    raise ValueError(
                        f"Keyword contains potentially malicious pattern: '{pattern}'"
                    )

        return v

    @field_validator("platform")
    @classmethod
    def validate_platform(cls, v: Optional[str]) -> Optional[str]:
        """Validate platform against allowed values."""
        if v is not None and v not in VALID_PLATFORMS:
            raise ValueError(
                f"Invalid platform. Must be one of: {', '.join(sorted(VALID_PLATFORMS))}"
            )
        return v

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        """Validate status against allowed values."""
        if v is not None and v not in VALID_STATUSES:
            raise ValueError(
                f"Invalid status. Must be one of: {', '.join(sorted(VALID_STATUSES))}"
            )
        return v

    @field_validator("validation_status")
    @classmethod
    def validate_validation_status(cls, v: Optional[str]) -> Optional[str]:
        """Validate validation_status against allowed values (T090b: FR-031)."""
        if v is not None and v not in {"valid", "failed"}:
            raise ValueError(
                "Invalid validation_status. Must be one of: 'valid', 'failed'"
            )
        return v

    @field_validator("date_from", "date_to")
    @classmethod
    def validate_date_format(cls, v: Optional[str]) -> Optional[str]:
        """Validate date is in ISO 8601 format (YYYY-MM-DD)."""
        if v is not None:
            try:
                # Attempt to parse as ISO 8601 date
                from datetime import date

                date.fromisoformat(v)
            except ValueError:
                raise ValueError(
                    f"Invalid date format: '{v}'. Expected ISO 8601 format (YYYY-MM-DD)"
                )
        return v

    @model_validator(mode="after")
    def validate_budget_range(self) -> "OpportunityFilters":
        """Validate budget_max >= budget_min if both provided."""
        if (
            self.budget_min is not None
            and self.budget_max is not None
            and self.budget_max < self.budget_min
        ):
            raise ValueError("budget_max must be greater than or equal to budget_min")
        return self

    @model_validator(mode="after")
    def validate_date_range(self) -> "OpportunityFilters":
        """Validate date_to >= date_from if both provided."""
        if self.date_from is not None and self.date_to is not None:
            # Parse ISO dates for comparison
            from datetime import date

            try:
                date_from = date.fromisoformat(self.date_from)
                date_to = date.fromisoformat(self.date_to)
                if date_to < date_from:
                    raise ValueError(
                        "date_to must be greater than or equal to date_from"
                    )
            except ValueError as e:
                if "Invalid isoformat string" in str(
                    e
                ) or "date_to must be greater" in str(e):
                    raise ValueError(
                        "Invalid date format. Use ISO 8601 format (YYYY-MM-DD)"
                    )
                raise
        return self


class PaginationMeta(BaseModel):
    """Pagination metadata.

    Used in: All paginated list responses
    """

    total: int = Field(..., description="Total number of results (filtered)")
    page: int = Field(..., description="Current page number (1-indexed)")
    limit: int = Field(..., description="Results per page")

    model_config = ConfigDict(from_attributes=True)


class OpportunityListResponse(BaseModel):
    """Paginated list response wrapper.

    Used in: GET /v1/opportunities (list view with filters)

    Structure:
    {
      "items": [...],  # List of OpportunitySummary
      "meta": {        # Pagination metadata
        "total": 150,
        "page": 1,
        "limit": 20
      }
    }
    """

    items: List[OpportunitySummary] = Field(..., description="List of opportunities")
    meta: PaginationMeta = Field(..., description="Pagination metadata")

    model_config = ConfigDict(from_attributes=True)


class ValidationErrorsResponse(BaseModel):
    """Validation errors response.

    Used in: GET /v1/opportunities/{id}/validation-errors

    Returns validation error codes for opportunities with status=validation_failed
    """

    validation_errors: Optional[List[str]] = Field(
        None, description="List of validation error codes (null if none)"
    )

    model_config = ConfigDict(from_attributes=True)


class ConversionRequest(BaseModel):
    """Request body for converting opportunity to tender."""

    project_name: Optional[str] = Field(None, max_length=255)


class ConversionResponse(BaseModel):
    """Response for successful opportunity conversion."""

    opportunity_id: str
    tender_id: int
    status: str
    created_at: str
    metadata_copied: Dict[str, Any]
    model_config = ConfigDict(from_attributes=True)


class RollbackRequest(BaseModel):
    """Request body for rolling back opportunity conversion (FR-026)."""

    rollback_reason: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Human-readable reason for rollback (required for audit trail)",
    )


class RollbackResponse(BaseModel):
    """Response for successful conversion rollback (FR-026)."""

    tender_id: int
    opportunity_id: str
    status: str
    rollback_timestamp: str
    rollback_reason: str
    idempotent: bool = Field(
        ..., description="True if rollback was already performed (idempotent operation)"
    )
    model_config = ConfigDict(from_attributes=True)
