from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from decision_twin.app.core.dependencies import get_open_role_service
from decision_twin.app.schemas.decision import (
    OpenRoleDeleteResponse,
    OpenRoleListResponse,
    OpenRoleRecord,
)
from decision_twin.app.services.open_roles import OpenRoleService

router = APIRouter(prefix="/api/v1/open-roles", tags=["open-roles"])


@router.get("", response_model=OpenRoleListResponse)
async def list_open_roles(
    limit: int = 50,
    status: str | None = None,
    q: str | None = None,
    open_role_service: OpenRoleService = Depends(get_open_role_service),
) -> OpenRoleListResponse:
    """Lists open leadership roles stored in the backend."""

    safe_limit = max(1, min(limit, 200))
    return await open_role_service.list_roles(limit=safe_limit, status=status, q=q)


@router.get("/{requisition_id}", response_model=OpenRoleRecord)
async def get_open_role(
    requisition_id: str,
    open_role_service: OpenRoleService = Depends(get_open_role_service),
) -> OpenRoleRecord:
    """Fetches a single stored open role, including inline candidates and scenario context."""

    return await open_role_service.get_role(requisition_id)


@router.post("", response_model=OpenRoleRecord, status_code=status.HTTP_201_CREATED)
async def create_open_role(
    role: OpenRoleRecord,
    open_role_service: OpenRoleService = Depends(get_open_role_service),
) -> OpenRoleRecord:
    """Creates or replaces an open role record using the requisition payload supplied by the UI."""

    return await open_role_service.upsert_role(role)


@router.put("/{requisition_id}", response_model=OpenRoleRecord)
async def update_open_role(
    requisition_id: str,
    role: OpenRoleRecord,
    open_role_service: OpenRoleService = Depends(get_open_role_service),
) -> OpenRoleRecord:
    """Updates an existing open role record."""

    if role.requisition_id != requisition_id:
        raise HTTPException(
            status_code=400,
            detail="Path requisition_id must match the requisition_id in the request body.",
        )
    return await open_role_service.upsert_role(role)


@router.delete("/{requisition_id}", response_model=OpenRoleDeleteResponse)
async def delete_open_role(
    requisition_id: str,
    open_role_service: OpenRoleService = Depends(get_open_role_service),
) -> OpenRoleDeleteResponse:
    """Deletes an open role record from backend storage."""

    return await open_role_service.delete_role(requisition_id)
