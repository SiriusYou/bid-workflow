"""
Role-Based Access Control (RBAC) Permission Decorators.

Provides permission checking decorators for FastAPI routes based on user roles.
Implements role hierarchy and resource-level permission checks.

Role Hierarchy (from docs/04-security-compliance/rbac.md):
- Admin: Full system access (all operations)
- BidManager: Project management and orchestration
- Reviewer: Domain-specific review permissions (Tech/Legal/Finance)
- RPAOps: RPA/automation operations
- Viewer: Read-only access

Security:
- Permission checks are enforced at route level
- Audit logging for permission denials (via FR-025)
- Follows principle of least privilege
"""

from enum import Enum
from typing import List

from fastapi import Depends, HTTPException, status

from .middleware import TokenData, get_current_active_user


class Role(str, Enum):
    """User roles for RBAC permission checking."""
    ADMIN = "admin"
    BID_MANAGER = "bid_manager"
    REVIEWER = "reviewer"
    RPA_OPS = "rpa_ops"
    VIEWER = "viewer"


class Permission(str, Enum):
    """Resource permissions for fine-grained access control."""
    # Opportunity permissions
    READ_OPPORTUNITIES = "read_opportunities"
    CONVERT_OPPORTUNITIES = "convert_opportunities"
    MANAGE_SUBSCRIPTIONS = "manage_subscriptions"

    # Tender permissions
    READ_TENDERS = "read_tenders"
    CREATE_TENDERS = "create_tenders"
    UPDATE_TENDERS = "update_tenders"
    DELETE_TENDERS = "delete_tenders"

    # Document permissions
    READ_DOCUMENTS = "read_documents"
    UPLOAD_DOCUMENTS = "upload_documents"
    DELETE_DOCUMENTS = "delete_documents"

    # Budget permissions
    READ_BUDGETS = "read_budgets"
    CREATE_BUDGETS = "create_budgets"
    UPDATE_BUDGETS = "update_budgets"

    # Decision permissions
    VIEW_DECISIONS = "view_decisions"
    MAKE_DECISIONS = "make_decisions"

    # Submission permissions
    VIEW_SUBMISSIONS = "view_submissions"
    MANAGE_SUBMISSIONS = "manage_submissions"

    # RPA permissions
    VIEW_RPA_QUEUE = "view_rpa_queue"
    RESOLVE_RPA_INTERVENTIONS = "resolve_rpa_interventions"

    # Platform monitoring
    VIEW_PLATFORM_HEALTH = "view_platform_health"
    MANAGE_PLATFORM_SETTINGS = "manage_platform_settings"

    # Admin permissions
    MANAGE_USERS = "manage_users"
    VIEW_AUDIT_LOGS = "view_audit_logs"


# Role to permissions mapping (defines what each role can do)
ROLE_PERMISSIONS = {
    Role.ADMIN: [perm for perm in Permission],  # Admin has all permissions

    Role.BID_MANAGER: [
        Permission.READ_OPPORTUNITIES,
        Permission.CONVERT_OPPORTUNITIES,
        Permission.MANAGE_SUBSCRIPTIONS,
        Permission.READ_TENDERS,
        Permission.CREATE_TENDERS,
        Permission.UPDATE_TENDERS,
        Permission.DELETE_TENDERS,
        Permission.READ_DOCUMENTS,
        Permission.UPLOAD_DOCUMENTS,
        Permission.DELETE_DOCUMENTS,
        Permission.READ_BUDGETS,
        Permission.CREATE_BUDGETS,
        Permission.UPDATE_BUDGETS,
        Permission.VIEW_DECISIONS,
        Permission.VIEW_SUBMISSIONS,
        Permission.MANAGE_SUBMISSIONS,
        Permission.VIEW_PLATFORM_HEALTH,
    ],

    Role.REVIEWER: [
        Permission.READ_OPPORTUNITIES,
        Permission.READ_TENDERS,
        Permission.READ_DOCUMENTS,
        Permission.READ_BUDGETS,
        Permission.VIEW_DECISIONS,
        Permission.VIEW_SUBMISSIONS,
    ],

    Role.RPA_OPS: [
        Permission.VIEW_RPA_QUEUE,
        Permission.RESOLVE_RPA_INTERVENTIONS,
        Permission.VIEW_SUBMISSIONS,
        Permission.VIEW_PLATFORM_HEALTH,
    ],

    Role.VIEWER: [
        Permission.READ_OPPORTUNITIES,
        Permission.READ_TENDERS,
        Permission.READ_DOCUMENTS,
        Permission.READ_BUDGETS,
        Permission.VIEW_DECISIONS,
        Permission.VIEW_SUBMISSIONS,
        Permission.VIEW_PLATFORM_HEALTH,
    ],
}


def has_permission(user_role: str, required_permission: Permission) -> bool:
    """
    Check if user role has the required permission.

    Args:
        user_role: User's role (from JWT token)
        required_permission: Permission to check

    Returns:
        True if user has permission, False otherwise
    """
    try:
        role = Role(user_role)
        return required_permission in ROLE_PERMISSIONS.get(role, [])
    except ValueError:
        # Invalid role
        return False


def require_roles(allowed_roles: List[Role]):
    """
    Dependency to check if user has one of the allowed roles.

    Args:
        allowed_roles: List of roles allowed to access the route

    Returns:
        Dependency function for FastAPI

    Usage:
        @router.post("/opportunities/{id}/convert")
        async def convert_opportunity(
            current_user: TokenData = Depends(require_roles([Role.BID_MANAGER, Role.ADMIN]))
        ):
            # Only BidManager and Admin can convert opportunities
            pass
    """
    async def check_role(current_user: TokenData = Depends(get_current_active_user)):
        try:
            user_role = Role(current_user.role)
            if user_role not in allowed_roles:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Insufficient permissions. Required roles: {[r.value for r in allowed_roles]}",
                )
            return current_user
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Invalid role: {current_user.role}",
            )

    return check_role


def require_permission(required_permission: Permission):
    """
    Dependency to check if user has a specific permission.

    Args:
        required_permission: Permission required to access the route

    Returns:
        Dependency function for FastAPI

    Usage:
        @router.delete("/documents/{id}")
        async def delete_document(
            current_user: TokenData = Depends(require_permission(Permission.DELETE_DOCUMENTS))
        ):
            # Only users with DELETE_DOCUMENTS permission can access
            pass
    """
    async def check_permission(current_user: TokenData = Depends(get_current_active_user)):
        if not has_permission(current_user.role, required_permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required permission: {required_permission.value}",
            )
        return current_user

    return check_permission


# Convenience dependencies for common role checks
require_admin = require_roles([Role.ADMIN])
require_bid_manager = require_roles([Role.BID_MANAGER, Role.ADMIN])
require_rpa_ops = require_roles([Role.RPA_OPS, Role.ADMIN])
require_viewer = require_roles([Role.VIEWER, Role.REVIEWER, Role.BID_MANAGER, Role.ADMIN])
