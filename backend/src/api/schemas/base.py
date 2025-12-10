"""
Base Pydantic schemas for common API patterns.

Provides reusable schema components for:
- Pagination (cursor-based and offset-based)
- Error responses
- Success responses
- Timestamp mixins
- Metadata structures

All schemas use Pydantic V2 with ConfigDict for better performance.
"""

from datetime import datetime
from typing import Generic, TypeVar, Optional, List, Any
from pydantic import BaseModel, ConfigDict, Field


# Generic type for paginated list responses
T = TypeVar("T")


class TimestampMixin(BaseModel):
    """Mixin for created_at and updated_at timestamps."""
    created_at: datetime = Field(..., description="Creation timestamp (UTC)")
    updated_at: datetime = Field(..., description="Last update timestamp (UTC)")

    model_config = ConfigDict(from_attributes=True)


class PaginationMeta(BaseModel):
    """Metadata for pagination responses."""
    total: int = Field(..., ge=0, description="Total number of items")
    page: int = Field(..., ge=1, description="Current page number (1-indexed)")
    page_size: int = Field(..., ge=1, le=100, description="Items per page")
    total_pages: int = Field(..., ge=0, description="Total number of pages")
    has_next: bool = Field(..., description="Whether there is a next page")
    has_prev: bool = Field(..., description="Whether there is a previous page")


class PaginatedResponse(BaseModel, Generic[T]):
    """
    Generic paginated list response (offset-based pagination).

    Example:
        PaginatedResponse[OpportunitySummary](
            items=[...],
            meta=PaginationMeta(total=150, page=2, page_size=20, ...)
        )
    """
    items: List[T] = Field(..., description="List of items for current page")
    meta: PaginationMeta = Field(..., description="Pagination metadata")

    model_config = ConfigDict(from_attributes=True)


class CursorMeta(BaseModel):
    """Metadata for cursor-based pagination."""
    next_cursor: Optional[str] = Field(None, description="Cursor for next page (None if last page)")
    prev_cursor: Optional[str] = Field(None, description="Cursor for previous page (None if first page)")
    count: int = Field(..., ge=0, description="Number of items in current page")


class CursorPaginatedResponse(BaseModel, Generic[T]):
    """
    Generic cursor-paginated list response (cursor-based pagination).

    More efficient for large datasets and real-time feeds where total count is expensive.

    Example:
        CursorPaginatedResponse[OpportunitySummary](
            items=[...],
            meta=CursorMeta(next_cursor="eyJpZCI6MTIzfQ==", ...)
        )
    """
    items: List[T] = Field(..., description="List of items for current page")
    meta: CursorMeta = Field(..., description="Cursor pagination metadata")

    model_config = ConfigDict(from_attributes=True)


class ErrorDetail(BaseModel):
    """Structured error detail for validation or business logic errors."""
    field: Optional[str] = Field(None, description="Field name for validation errors")
    message: str = Field(..., description="Human-readable error message")
    code: Optional[str] = Field(None, description="Machine-readable error code (e.g., 'INVALID_FORMAT')")


class ErrorResponse(BaseModel):
    """
    Standard error response format for all API errors.

    Used for:
    - Validation errors (422)
    - Business logic errors (400)
    - Authorization errors (403)
    - Not found errors (404)
    - Internal server errors (500)

    Example:
        ErrorResponse(
            error="VALIDATION_ERROR",
            message="Invalid budget range",
            details=[
                ErrorDetail(field="budget_max", message="Must be greater than budget_min", code="INVALID_RANGE")
            ]
        )
    """
    error: str = Field(..., description="Error type (e.g., 'VALIDATION_ERROR', 'NOT_FOUND')")
    message: str = Field(..., description="Human-readable error message")
    details: Optional[List[ErrorDetail]] = Field(None, description="Additional error details")
    request_id: Optional[str] = Field(None, description="Request ID for error tracking")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "error": "VALIDATION_ERROR",
                "message": "Budget max must be greater than budget min",
                "details": [
                    {
                        "field": "budget_max",
                        "message": "Must be greater than budget_min",
                        "code": "INVALID_RANGE"
                    }
                ]
            }
        }
    )


class SuccessResponse(BaseModel):
    """
    Generic success response for operations without data payload.

    Used for:
    - Delete operations
    - Update confirmations
    - Batch operations

    Example:
        SuccessResponse(
            success=True,
            message="Subscription successfully deleted",
            affected_count=1
        )
    """
    success: bool = Field(True, description="Operation success status")
    message: str = Field(..., description="Success message")
    affected_count: Optional[int] = Field(None, ge=0, description="Number of affected records")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Operation completed successfully",
                "affected_count": 5
            }
        }
    )


class HealthCheckResponse(BaseModel):
    """Health check response for monitoring endpoints."""
    status: str = Field(..., description="Service status: 'healthy', 'degraded', 'failing'")
    timestamp: datetime = Field(..., description="Check timestamp (UTC)")
    version: str = Field(..., description="API version")
    database: str = Field(..., description="Database connection status")
    redis: str = Field(..., description="Redis connection status")


class BatchOperationRequest(BaseModel):
    """Generic batch operation request."""
    ids: List[str] = Field(..., min_length=1, max_length=100, description="List of resource IDs (max 100)")


class BatchOperationResponse(BaseModel):
    """Response for batch operations with partial success handling."""
    success_count: int = Field(..., ge=0, description="Number of successful operations")
    failure_count: int = Field(..., ge=0, description="Number of failed operations")
    errors: Optional[List[ErrorDetail]] = Field(None, description="Details of failed operations")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success_count": 45,
                "failure_count": 5,
                "errors": [
                    {
                        "field": "ids[3]",
                        "message": "Opportunity not found",
                        "code": "NOT_FOUND"
                    }
                ]
            }
        }
    )
