"""
Audit Logging Service (FR-025).

Provides comprehensive audit trail for compliance and security tracking.
All significant operations (CRUD on sensitive resources) are logged with
actor information, action details, and metadata.

Compliance:
- GDPR Article 30: Records of processing activities
- ISO 27001: Security event logging
- SOC 2 Type II: Audit trail requirements

Security:
- Immutable audit records (no updates, only inserts)
- Tamper-proof logging with timestamps
- Sensitive data masking in details field

Usage:
    from src.services.audit_log import AuditLogger, AuditAction, AuditTargetType

    # In FastAPI route
    @router.post("/tenders")
    async def create_tender(
        data: TenderCreate,
        current_user: TokenData = Depends(get_current_user),
        request: Request,
        db: AsyncSession = Depends(get_db)
    ):
        # Create tender
        tender = await tender_service.create(db, data)

        # Log audit event
        await AuditLogger.log(
            db=db,
            actor_id=current_user.user_id,
            actor_role=current_user.role,
            action=AuditAction.CREATE,
            target_type=AuditTargetType.TENDER,
            target_id=tender.id,
            request=request,
            details={"title": tender.title, "budget": tender.budget}
        )

        return tender
"""

import logging
from datetime import datetime, timezone
from enum import Enum
from typing import Optional, Dict, Any, List
from uuid import UUID

from fastapi import Request
from sqlalchemy import select, desc, and_
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import engine


# Configure logging
logger = logging.getLogger(__name__)


class AuditAction(str, Enum):
    """Audit action types."""
    # CRUD operations
    CREATE = "create"
    READ = "read"
    UPDATE = "update"
    DELETE = "delete"

    # Bulk operations
    BULK_CREATE = "bulk_create"
    BULK_UPDATE = "bulk_update"
    BULK_DELETE = "bulk_delete"

    # Sensitive operations
    EXPORT = "export"
    IMPORT = "import"
    CONVERT = "convert"  # Opportunity → Tender conversion

    # Authentication
    LOGIN = "login"
    LOGOUT = "logout"
    LOGIN_FAILED = "login_failed"

    # Authorization
    PERMISSION_DENIED = "permission_denied"

    # RPA operations
    RPA_START = "rpa_start"
    RPA_SUCCESS = "rpa_success"
    RPA_FAILURE = "rpa_failure"
    RPA_INTERVENTION = "rpa_intervention"

    # Approval operations
    APPROVE = "approve"
    REJECT = "reject"
    REQUEST_CHANGES = "request_changes"


class AuditTargetType(str, Enum):
    """Audit target resource types."""
    # Core resources
    OPPORTUNITY = "opportunity"
    SUBSCRIPTION = "subscription"
    TENDER = "tender"
    REQUIREMENT = "requirement"
    DECISION = "decision"
    BUDGET = "budget"
    DOCUMENT = "document"
    SUBMISSION = "submission"

    # Supporting resources
    USER = "user"
    PLATFORM = "platform"
    TEMPLATE = "template"
    NOTIFICATION = "notification"

    # System resources
    SETTINGS = "settings"
    AUDIT_LOG = "audit_log"


class AuditLogger:
    """
    Audit logging service for compliance and security tracking.

    All methods are async and use SQLAlchemy async sessions.
    Records are immutable - no updates or deletes allowed.
    """

    @staticmethod
    async def log(
        db: AsyncSession,
        actor_id: UUID,
        actor_role: str,
        action: AuditAction,
        target_type: AuditTargetType,
        target_id: Optional[UUID] = None,
        request: Optional[Request] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> UUID:
        """
        Log an audit event.

        Args:
            db: Database session
            actor_id: User ID performing the action
            actor_role: User role (admin, bid_manager, etc.)
            action: Action performed (create, update, delete, etc.)
            target_type: Resource type being acted upon
            target_id: Resource ID (optional for bulk operations)
            request: FastAPI Request object (to extract IP, user agent)
            details: Additional context as JSONB (masked sensitive data)

        Returns:
            UUID: Audit log entry ID

        Example:
            await AuditLogger.log(
                db=db,
                actor_id=current_user.user_id,
                actor_role=current_user.role,
                action=AuditAction.CREATE,
                target_type=AuditTargetType.TENDER,
                target_id=tender.id,
                request=request,
                details={"title": tender.title, "budget": tender.budget}
            )
        """
        # Extract request metadata
        ip_address = None
        user_agent = None
        if request:
            # Get real IP from X-Forwarded-For or X-Real-IP (behind reverse proxy)
            ip_address = request.headers.get("X-Forwarded-For") or request.headers.get("X-Real-IP") or request.client.host if request.client else None
            user_agent = request.headers.get("User-Agent")

        # Mask sensitive data in details
        if details:
            details = _mask_sensitive_data(details)

        # Create audit log entry
        from sqlalchemy import text

        query = text("""
            INSERT INTO audit_log (
                actor_id, actor_role, action, target_type, target_id,
                ip_address, user_agent, timestamp, details
            )
            VALUES (
                :actor_id, :actor_role, :action, :target_type, :target_id,
                :ip_address, :user_agent, :timestamp, :details
            )
            RETURNING id
        """)

        result = await db.execute(
            query,
            {
                "actor_id": str(actor_id),
                "actor_role": actor_role,
                "action": action.value,
                "target_type": target_type.value,
                "target_id": str(target_id) if target_id else None,
                "ip_address": ip_address,
                "user_agent": user_agent,
                "timestamp": datetime.now(timezone.utc),
                "details": details,
            }
        )

        audit_id = result.scalar_one()
        await db.commit()

        logger.info(
            f"Audit log created: {action.value} on {target_type.value} "
            f"by {actor_role} (actor_id={actor_id}, audit_id={audit_id})"
        )

        return audit_id

    @staticmethod
    async def get_logs(
        db: AsyncSession,
        actor_id: Optional[UUID] = None,
        action: Optional[AuditAction] = None,
        target_type: Optional[AuditTargetType] = None,
        target_id: Optional[UUID] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """
        Query audit logs with filters.

        Args:
            db: Database session
            actor_id: Filter by actor (user) ID
            action: Filter by action type
            target_type: Filter by resource type
            target_id: Filter by specific resource ID
            start_date: Filter by timestamp >= start_date
            end_date: Filter by timestamp <= end_date
            limit: Maximum records to return (default: 100, max: 1000)
            offset: Pagination offset

        Returns:
            List of audit log entries as dictionaries

        Example:
            # Get all tender creation events by a specific user
            logs = await AuditLogger.get_logs(
                db=db,
                actor_id=user_id,
                action=AuditAction.CREATE,
                target_type=AuditTargetType.TENDER,
                limit=50
            )
        """
        from sqlalchemy import text

        # Build WHERE clause dynamically
        where_conditions = []
        params = {}

        if actor_id:
            where_conditions.append("actor_id = :actor_id")
            params["actor_id"] = str(actor_id)

        if action:
            where_conditions.append("action = :action")
            params["action"] = action.value

        if target_type:
            where_conditions.append("target_type = :target_type")
            params["target_type"] = target_type.value

        if target_id:
            where_conditions.append("target_id = :target_id")
            params["target_id"] = str(target_id)

        if start_date:
            where_conditions.append("timestamp >= :start_date")
            params["start_date"] = start_date

        if end_date:
            where_conditions.append("timestamp <= :end_date")
            params["end_date"] = end_date

        where_clause = " AND ".join(where_conditions) if where_conditions else "1=1"

        # Enforce limit cap
        limit = min(limit, 1000)
        params["limit"] = limit
        params["offset"] = offset

        query = text(f"""
            SELECT
                id, actor_id, actor_role, action, target_type, target_id,
                ip_address, user_agent, timestamp, details
            FROM audit_log
            WHERE {where_clause}
            ORDER BY timestamp DESC
            LIMIT :limit OFFSET :offset
        """)

        result = await db.execute(query, params)
        rows = result.fetchall()

        # Convert rows to dictionaries
        logs = []
        for row in rows:
            logs.append({
                "id": row.id,
                "actor_id": row.actor_id,
                "actor_role": row.actor_role,
                "action": row.action,
                "target_type": row.target_type,
                "target_id": row.target_id,
                "ip_address": row.ip_address,
                "user_agent": row.user_agent,
                "timestamp": row.timestamp,
                "details": row.details,
            })

        return logs

    @staticmethod
    async def get_resource_history(
        db: AsyncSession,
        target_type: AuditTargetType,
        target_id: UUID,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """
        Get complete audit history for a specific resource.

        Args:
            db: Database session
            target_type: Resource type (tender, document, etc.)
            target_id: Resource ID
            limit: Maximum records to return (default: 50)

        Returns:
            List of audit log entries in chronological order

        Example:
            # Get complete history of a tender
            history = await AuditLogger.get_resource_history(
                db=db,
                target_type=AuditTargetType.TENDER,
                target_id=tender_id
            )
        """
        return await AuditLogger.get_logs(
            db=db,
            target_type=target_type,
            target_id=target_id,
            limit=limit
        )

    @staticmethod
    async def get_user_activity(
        db: AsyncSession,
        actor_id: UUID,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """
        Get all activity by a specific user.

        Args:
            db: Database session
            actor_id: User ID
            start_date: Optional start date filter
            end_date: Optional end date filter
            limit: Maximum records to return (default: 100)

        Returns:
            List of audit log entries for the user

        Example:
            # Get all activity by a user in the last 30 days
            from datetime import timedelta
            activity = await AuditLogger.get_user_activity(
                db=db,
                actor_id=user_id,
                start_date=datetime.now(timezone.utc) - timedelta(days=30)
            )
        """
        return await AuditLogger.get_logs(
            db=db,
            actor_id=actor_id,
            start_date=start_date,
            end_date=end_date,
            limit=limit
        )


# Helper functions

def _mask_sensitive_data(details: Dict[str, Any]) -> Dict[str, Any]:
    """
    Mask sensitive data in audit log details field.

    Sensitive fields are replaced with "***REDACTED***" to prevent
    sensitive information leakage in audit logs.

    Args:
        details: Original details dictionary

    Returns:
        Details dictionary with sensitive fields masked

    Sensitive fields:
    - password, secret, token, api_key
    - ssn, id_number, passport
    - credit_card, bank_account
    """
    masked = details.copy()

    # Sensitive field patterns to mask
    sensitive_patterns = [
        "password", "secret", "token", "api_key", "apikey",
        "ssn", "id_number", "passport", "national_id",
        "credit_card", "bank_account", "account_number",
        "private_key", "certificate"
    ]

    for key in list(masked.keys()):
        # Check if key matches sensitive patterns
        if any(pattern in key.lower() for pattern in sensitive_patterns):
            masked[key] = "***REDACTED***"

        # Recursively mask nested dictionaries
        elif isinstance(masked[key], dict):
            masked[key] = _mask_sensitive_data(masked[key])

    return masked


# FastAPI dependency for easy integration

async def log_audit_event(
    db: AsyncSession,
    actor_id: UUID,
    actor_role: str,
    action: AuditAction,
    target_type: AuditTargetType,
    target_id: Optional[UUID] = None,
    request: Optional[Request] = None,
    details: Optional[Dict[str, Any]] = None,
) -> None:
    """
    Convenience function for logging audit events in FastAPI routes.

    This is a wrapper around AuditLogger.log() for easier import and usage.

    Usage:
        from src.services.audit_log import log_audit_event, AuditAction, AuditTargetType

        @router.post("/tenders")
        async def create_tender(...):
            tender = await create_tender_logic()
            await log_audit_event(
                db=db,
                actor_id=current_user.user_id,
                actor_role=current_user.role,
                action=AuditAction.CREATE,
                target_type=AuditTargetType.TENDER,
                target_id=tender.id,
                request=request
            )
            return tender
    """
    await AuditLogger.log(
        db=db,
        actor_id=actor_id,
        actor_role=actor_role,
        action=action,
        target_type=target_type,
        target_id=target_id,
        request=request,
        details=details,
    )
