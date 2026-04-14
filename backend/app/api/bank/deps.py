"""Shared dependencies for bank-side API endpoints."""

from fastapi import Depends, HTTPException, status

from ...core.auth import get_current_user
from ...models import User, RoleEnum

BANK_ROLES = frozenset({
    RoleEnum.BANK_USER,
    RoleEnum.BANK_EXECUTIVE,
    RoleEnum.FINANCE,
    # Architect is a cross-functional reviewer: needs read/write access to bank
    # baselines for technical sign-off (approval workflow stage 1).
    RoleEnum.ARCHITECT,
    # Bank admin: full-workflow demo role — can run estimation, approve both
    # stages, and publish the RFP without switching accounts.
    RoleEnum.BANK_ADMIN,
})
VENDOR_ROLES = frozenset({RoleEnum.SALES})


def require_bank_role(current_user: User = Depends(get_current_user)) -> User:
    """FastAPI dependency: restrict endpoint to bank-side roles.

    Allowed roles: bank_user, bank_executive, finance, architect, bank_admin.
    Raises HTTP 403 for admin/sales (vendor) users.
    """
    if current_user.role not in BANK_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bank role required (bank_user, bank_executive, finance, architect, or bank_admin)",
        )
    return current_user
