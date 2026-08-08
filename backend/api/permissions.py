# RBAC enforcement for REST routes
"""
ClientIQ — API Permission Dependencies
Single source of truth for "does this role have this permission" checks on
REST endpoints. Mirrors backend/agents/compliance_agent.py::ROLE_PERMISSIONS
so the AI-query pipeline and the REST API can never drift out of sync.

Usage:
    @router.get("/audit-logs", dependencies=[Depends(require_permission("read_audit_logs"))])
    ...

    @router.get("/users", dependencies=[Depends(require_admin)])
    ...
"""

from fastapi import Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from backend.agents.compliance_agent import ROLE_PERMISSIONS
from backend.api.routes_auth import get_current_user
from backend.database.connection import get_db
from backend.database.models import Role
from backend.utils.logger import logger


async def get_current_role_name(current_user, db: AsyncSession) -> str:
    """Resolve the caller's role name from the DB (never trust a client-supplied value)."""
    role = await db.scalar(select(Role).where(Role.id == current_user.role_id))
    return role.name if role else "viewer"


async def get_current_user_with_role(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Dependency that returns (user, role_name) for handlers that need the role too."""
    role_name = await get_current_role_name(current_user, db)
    return current_user, role_name


def require_permission(permission: str):
    """
    Dependency factory: 403s unless the caller's role grants `permission`
    per ROLE_PERMISSIONS (the same matrix enforced in the AI query pipeline).
    """

    async def _dependency(
        current_user=Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ):
        role_name = await get_current_role_name(current_user, db)
        allowed = ROLE_PERMISSIONS.get(role_name, ROLE_PERMISSIONS["viewer"]).get(permission, False)
        if not allowed:
            logger.warning(
                "[RBAC] Denied user={} role={} permission={}",
                current_user.id, role_name, permission,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Your role ('{role_name}') does not have '{permission}' permission.",
            )
        return current_user

    return _dependency


async def require_admin(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Dependency: 403s unless the caller's role is exactly 'admin'."""
    role_name = await get_current_role_name(current_user, db)
    if role_name != "admin":
        logger.warning("[RBAC] Denied admin-only route to user={} role={}", current_user.id, role_name)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This action requires the admin role.",
        )
    return current_user