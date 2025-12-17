"""
=============================================================================
IQ-167 V5.0 ULTRA - User API Endpoints
=============================================================================
© 2024-2025 Maxam Capital Management LLC
REST API endpoints for user management
=============================================================================
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    CurrentUser,
    get_current_active_user,
    require_admin,
    require_role,
)
from app.db.database import get_db
from app.schemas.user import (
    ErrorResponse,
    FundMembershipResponse,
    NotificationSettingsUpdate,
    UserActivityFilter,
    UserActivityListResponse,
    UserAdminUpdate,
    UserCreate,
    UserDetailResponse,
    UserFilter,
    UserListResponse,
    UserPreferencesUpdate,
    UserResponse,
    UserRoleUpdate,
    UserStatusUpdate,
    UserUpdate,
)
from app.services.user_service import (
    EmailExistsError,
    InvalidOperationError,
    UserNotFoundError,
    UserService,
)

router = APIRouter(prefix="/users", tags=["Users"])


# =============================================================================
# DEPENDENCY
# =============================================================================


def get_user_service(
    session: AsyncSession = Depends(get_db),
) -> UserService:
    """Get user service instance."""
    return UserService(session)


# Type aliases
UserServiceDep = Annotated[UserService, Depends(get_user_service)]
CurrentUserDep = Annotated[CurrentUser, Depends(get_current_active_user)]
AdminUserDep = Annotated[CurrentUser, Depends(require_admin())]


# =============================================================================
# PROFILE ENDPOINTS (Current User)
# =============================================================================


@router.get(
    "/me",
    response_model=UserDetailResponse,
    summary="Get current user profile",
    description="Get the profile of the currently authenticated user.",
)
async def get_current_user_profile(
    current_user: CurrentUserDep,
    service: UserServiceDep,
) -> UserDetailResponse:
    """Get current user's profile."""
    return await service.get_user(current_user.id, include_details=True)


@router.put(
    "/me",
    response_model=UserResponse,
    summary="Update current user profile",
    description="Update the profile of the currently authenticated user.",
)
async def update_current_user_profile(
    data: UserUpdate,
    current_user: CurrentUserDep,
    service: UserServiceDep,
) -> UserResponse:
    """Update current user's profile."""
    return await service.update_user(current_user.id, data, updated_by=current_user.id)


@router.put(
    "/me/preferences",
    response_model=UserResponse,
    summary="Update user preferences",
    description="Update the preferences of the currently authenticated user.",
)
async def update_current_user_preferences(
    data: UserPreferencesUpdate,
    current_user: CurrentUserDep,
    service: UserServiceDep,
) -> UserResponse:
    """Update current user's preferences."""
    return await service.update_preferences(current_user.id, data.preferences)


@router.put(
    "/me/notifications",
    response_model=UserResponse,
    summary="Update notification settings",
    description="Update notification settings for the current user.",
)
async def update_notification_settings(
    data: NotificationSettingsUpdate,
    current_user: CurrentUserDep,
    service: UserServiceDep,
) -> UserResponse:
    """Update notification settings."""
    settings = data.model_dump(exclude_unset=True)
    return await service.update_notification_settings(current_user.id, settings)


@router.get(
    "/me/activity",
    response_model=UserActivityListResponse,
    summary="Get current user activity",
    description="Get activity log for the current user.",
)
async def get_current_user_activity(
    current_user: CurrentUserDep,
    service: UserServiceDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    event_type: str | None = None,
) -> UserActivityListResponse:
    """Get current user's activity log."""
    filters = UserActivityFilter(
        page=page,
        page_size=page_size,
        event_type=event_type,
    )
    return await service.get_user_activity(current_user.id, filters)


@router.get(
    "/me/funds",
    response_model=list[FundMembershipResponse],
    summary="Get user's fund memberships",
    description="Get list of funds the current user belongs to.",
)
async def get_current_user_funds(
    current_user: CurrentUserDep,
    service: UserServiceDep,
) -> list[FundMembershipResponse]:
    """Get current user's fund memberships."""
    return await service.get_user_funds(current_user.id)


# =============================================================================
# ADMIN ENDPOINTS
# =============================================================================


@router.get(
    "",
    response_model=UserListResponse,
    summary="List all users",
    description="List all users with filtering and pagination. Admin only.",
    dependencies=[Depends(require_admin())],
)
async def list_users(
    service: UserServiceDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sort_by: str = Query("created_at"),
    sort_order: str = Query("desc"),
    search: str | None = None,
    role: str | None = None,
    status: str | None = None,
    email_verified: bool | None = None,
    mfa_enabled: bool | None = None,
) -> UserListResponse:
    """List users with filters."""
    filters = UserFilter(
        page=page,
        page_size=page_size,
        sort_by=sort_by,
        sort_order=sort_order,
        search=search,
        role=role,
        status=status,
        email_verified=email_verified,
        mfa_enabled=mfa_enabled,
    )
    return await service.list_users(filters)


@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new user",
    description="Create a new user account. Admin only.",
    dependencies=[Depends(require_admin())],
)
async def create_user(
    data: UserCreate,
    admin_user: AdminUserDep,
    service: UserServiceDep,
) -> UserResponse:
    """Create a new user."""
    try:
        return await service.create_user(data, created_by=admin_user.id)
    except EmailExistsError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": e.message, "code": e.code},
        )


@router.get(
    "/{user_id}",
    response_model=UserDetailResponse,
    summary="Get user by ID",
    description="Get user details by ID. Admin only.",
    dependencies=[Depends(require_admin())],
)
async def get_user(
    user_id: UUID,
    service: UserServiceDep,
) -> UserDetailResponse:
    """Get user by ID."""
    try:
        return await service.get_user(user_id, include_details=True)
    except UserNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": e.message, "code": e.code},
        )


@router.put(
    "/{user_id}",
    response_model=UserResponse,
    summary="Update user",
    description="Update user details. Admin only.",
    dependencies=[Depends(require_admin())],
)
async def update_user(
    user_id: UUID,
    data: UserAdminUpdate,
    admin_user: AdminUserDep,
    service: UserServiceDep,
) -> UserResponse:
    """Update user."""
    try:
        return await service.admin_update_user(user_id, data, admin_id=admin_user.id)
    except UserNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": e.message, "code": e.code},
        )
    except EmailExistsError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": e.message, "code": e.code},
        )


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete user",
    description="Delete (deactivate) a user account. Admin only.",
    dependencies=[Depends(require_admin())],
)
async def delete_user(
    user_id: UUID,
    admin_user: AdminUserDep,
    service: UserServiceDep,
    hard_delete: bool = Query(False, description="Permanently delete user"),
) -> None:
    """Delete user."""
    try:
        await service.delete_user(user_id, deleted_by=admin_user.id, hard_delete=hard_delete)
    except UserNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": e.message, "code": e.code},
        )


# =============================================================================
# STATUS MANAGEMENT
# =============================================================================


@router.post(
    "/{user_id}/activate",
    response_model=UserResponse,
    summary="Activate user",
    description="Activate a user account. Admin only.",
    dependencies=[Depends(require_admin())],
)
async def activate_user(
    user_id: UUID,
    admin_user: AdminUserDep,
    service: UserServiceDep,
) -> UserResponse:
    """Activate user account."""
    try:
        return await service.activate_user(user_id, admin_id=admin_user.id)
    except UserNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": e.message, "code": e.code},
        )


@router.post(
    "/{user_id}/suspend",
    response_model=UserResponse,
    summary="Suspend user",
    description="Suspend a user account. Admin only.",
    dependencies=[Depends(require_admin())],
)
async def suspend_user(
    user_id: UUID,
    data: UserStatusUpdate,
    admin_user: AdminUserDep,
    service: UserServiceDep,
) -> UserResponse:
    """Suspend user account."""
    try:
        return await service.suspend_user(user_id, admin_id=admin_user.id, reason=data.reason)
    except UserNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": e.message, "code": e.code},
        )


@router.post(
    "/{user_id}/deactivate",
    response_model=UserResponse,
    summary="Deactivate user",
    description="Deactivate a user account. Admin only.",
    dependencies=[Depends(require_admin())],
)
async def deactivate_user(
    user_id: UUID,
    admin_user: AdminUserDep,
    service: UserServiceDep,
) -> UserResponse:
    """Deactivate user account."""
    try:
        return await service.deactivate_user(user_id, admin_id=admin_user.id)
    except UserNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": e.message, "code": e.code},
        )


# =============================================================================
# ROLE MANAGEMENT
# =============================================================================


@router.put(
    "/{user_id}/role",
    response_model=UserResponse,
    summary="Change user role",
    description="Change a user's role. Admin only.",
    dependencies=[Depends(require_admin())],
)
async def change_user_role(
    user_id: UUID,
    data: UserRoleUpdate,
    admin_user: AdminUserDep,
    service: UserServiceDep,
) -> UserResponse:
    """Change user role."""
    try:
        return await service.change_role(
            user_id,
            new_role=data.role.value,
            admin_id=admin_user.id,
            reason=data.reason,
        )
    except UserNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": e.message, "code": e.code},
        )


# =============================================================================
# USER ACTIVITY
# =============================================================================


@router.get(
    "/{user_id}/activity",
    response_model=UserActivityListResponse,
    summary="Get user activity",
    description="Get activity log for a specific user. Admin only.",
    dependencies=[Depends(require_admin())],
)
async def get_user_activity(
    user_id: UUID,
    service: UserServiceDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    event_type: str | None = None,
) -> UserActivityListResponse:
    """Get user activity log."""
    filters = UserActivityFilter(
        page=page,
        page_size=page_size,
        event_type=event_type,
    )
    try:
        return await service.get_user_activity(user_id, filters)
    except UserNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": e.message, "code": e.code},
        )


# =============================================================================
# FUND MEMBERSHIPS
# =============================================================================


@router.get(
    "/{user_id}/funds",
    response_model=list[FundMembershipResponse],
    summary="Get user's fund memberships",
    description="Get list of funds a user belongs to. Admin only.",
    dependencies=[Depends(require_admin())],
)
async def get_user_funds(
    user_id: UUID,
    service: UserServiceDep,
) -> list[FundMembershipResponse]:
    """Get user's fund memberships."""
    try:
        return await service.get_user_funds(user_id)
    except UserNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": e.message, "code": e.code},
        )


# =============================================================================
# STATISTICS
# =============================================================================


@router.get(
    "/stats/summary",
    response_model=dict,
    summary="Get user statistics",
    description="Get user statistics and counts. Admin only.",
    dependencies=[Depends(require_admin())],
)
async def get_user_stats(
    service: UserServiceDep,
) -> dict:
    """Get user statistics."""
    return await service.get_user_stats()
