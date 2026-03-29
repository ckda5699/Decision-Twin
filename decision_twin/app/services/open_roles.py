from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod

from google.cloud import firestore
from google.cloud.firestore import Client as FirestoreClient

from decision_twin.app.core.errors import PersistenceError, ResourceNotFoundError
from decision_twin.app.schemas.decision import (
    OpenRoleDeleteResponse,
    OpenRoleListResponse,
    OpenRoleRecord,
    OpenRoleSummary,
)


class OpenRoleRepository(ABC):
    """Contract for open-role storage and retrieval."""

    @abstractmethod
    async def list_roles(
        self,
        *,
        limit: int = 50,
        status: str | None = None,
        q: str | None = None,
    ) -> OpenRoleListResponse:
        raise NotImplementedError

    @abstractmethod
    async def get_role(self, requisition_id: str) -> OpenRoleRecord:
        raise NotImplementedError

    @abstractmethod
    async def upsert_role(self, role: OpenRoleRecord) -> OpenRoleRecord:
        raise NotImplementedError

    @abstractmethod
    async def delete_role(self, requisition_id: str) -> OpenRoleDeleteResponse:
        raise NotImplementedError


class InMemoryOpenRoleRepository(OpenRoleRepository):
    """Local/dev open-role storage backed by memory."""

    def __init__(self, seed_roles: list[OpenRoleRecord] | None = None) -> None:
        roles = seed_roles or []
        self._roles = {role.requisition_id: role for role in roles}

    async def list_roles(
        self,
        *,
        limit: int = 50,
        status: str | None = None,
        q: str | None = None,
    ) -> OpenRoleListResponse:
        filtered = _filter_roles(
            list(self._roles.values()),
            status=status,
            q=q,
        )
        returned = filtered[:limit]
        return OpenRoleListResponse(
            total_roles=len(filtered),
            returned_count=len(returned),
            roles=[_to_open_role_summary(role) for role in returned],
        )

    async def get_role(self, requisition_id: str) -> OpenRoleRecord:
        role = self._roles.get(requisition_id)
        if role is None:
            raise ResourceNotFoundError(f"Open role '{requisition_id}' was not found.")
        return role

    async def upsert_role(self, role: OpenRoleRecord) -> OpenRoleRecord:
        self._roles[role.requisition_id] = role
        return role

    async def delete_role(self, requisition_id: str) -> OpenRoleDeleteResponse:
        if requisition_id not in self._roles:
            raise ResourceNotFoundError(f"Open role '{requisition_id}' was not found.")
        del self._roles[requisition_id]
        return OpenRoleDeleteResponse(deleted=True, requisition_id=requisition_id)


class FirestoreOpenRoleRepository(OpenRoleRepository):
    """Firestore-backed open-role storage."""

    def __init__(
        self,
        client: FirestoreClient,
        *,
        collection_prefix: str = "decision_twin",
    ) -> None:
        self._client = client
        self._collection = client.collection(f"{collection_prefix}_open_roles")

    async def list_roles(
        self,
        *,
        limit: int = 50,
        status: str | None = None,
        q: str | None = None,
    ) -> OpenRoleListResponse:
        documents = await self._execute(
            lambda: list(
                self._collection.order_by(
                    "created_at", direction=firestore.Query.DESCENDING
                ).stream()
            )
        )
        roles = [
            OpenRoleRecord.model_validate(document.to_dict()["open_role"])
            for document in documents
        ]
        filtered = _filter_roles(roles, status=status, q=q)
        returned = filtered[:limit]
        return OpenRoleListResponse(
            total_roles=len(filtered),
            returned_count=len(returned),
            roles=[_to_open_role_summary(role) for role in returned],
        )

    async def get_role(self, requisition_id: str) -> OpenRoleRecord:
        snapshot = await self._execute(lambda: self._collection.document(requisition_id).get())
        if not snapshot.exists:
            raise ResourceNotFoundError(f"Open role '{requisition_id}' was not found.")
        payload = snapshot.to_dict()["open_role"]
        return OpenRoleRecord.model_validate(payload)

    async def upsert_role(self, role: OpenRoleRecord) -> OpenRoleRecord:
        payload = role.model_dump(mode="json")

        def _write() -> None:
            self._collection.document(role.requisition_id).set(
                {
                    "open_role": payload,
                    "requisition_id": role.requisition_id,
                    "created_at": role.created_at,
                    "created_by": role.created_by,
                    "status": role.status.value,
                    "title": role.role.title,
                    "department": role.role.department,
                    "location": role.role.location,
                    "region": role.role.region or role.scenario.region,
                }
            )

        await self._execute(_write)
        return role

    async def delete_role(self, requisition_id: str) -> OpenRoleDeleteResponse:
        snapshot = await self._execute(lambda: self._collection.document(requisition_id).get())
        if not snapshot.exists:
            raise ResourceNotFoundError(f"Open role '{requisition_id}' was not found.")
        await self._execute(lambda: self._collection.document(requisition_id).delete())
        return OpenRoleDeleteResponse(deleted=True, requisition_id=requisition_id)

    async def _execute(self, operation):
        try:
            return await asyncio.to_thread(operation)
        except Exception as exc:  # pragma: no cover
            raise PersistenceError(f"Firestore open-role storage failed: {exc}") from exc


class OpenRoleService:
    """Open-role querying and CRUD operations."""

    def __init__(self, repository: OpenRoleRepository) -> None:
        self._repository = repository

    async def list_roles(
        self,
        *,
        limit: int = 50,
        status: str | None = None,
        q: str | None = None,
    ) -> OpenRoleListResponse:
        return await self._repository.list_roles(limit=limit, status=status, q=q)

    async def get_role(self, requisition_id: str) -> OpenRoleRecord:
        return await self._repository.get_role(requisition_id)

    async def upsert_role(self, role: OpenRoleRecord) -> OpenRoleRecord:
        return await self._repository.upsert_role(role)

    async def delete_role(self, requisition_id: str) -> OpenRoleDeleteResponse:
        return await self._repository.delete_role(requisition_id)


def _to_open_role_summary(role: OpenRoleRecord) -> OpenRoleSummary:
    return OpenRoleSummary(
        requisition_id=role.requisition_id,
        created_at=role.created_at,
        created_by=role.created_by,
        status=role.status,
        role_id=role.role.role_id,
        title=role.role.title,
        level=role.role.level,
        department=role.role.department,
        location=role.role.location,
        region=role.role.region or role.scenario.region,
        candidate_count=len(role.candidates),
    )


def _filter_roles(
    roles: list[OpenRoleRecord],
    *,
    status: str | None,
    q: str | None,
) -> list[OpenRoleRecord]:
    normalized_status = status.strip().lower() if status else None
    normalized_q = q.strip().lower() if q else None

    def _matches(role: OpenRoleRecord) -> bool:
        if normalized_status and role.status.value != normalized_status:
            return False
        if normalized_q:
            haystack = " ".join(
                [
                    role.requisition_id,
                    role.created_by,
                    role.role.title,
                    role.role.department or "",
                    role.role.location or "",
                    role.role.region or "",
                    role.role.base_role_summary,
                    role.scenario.title or "",
                    role.scenario.business_scenario,
                ]
            ).lower()
            if normalized_q not in haystack:
                return False
        return True

    return sorted(
        (role for role in roles if _matches(role)),
        key=lambda role: role.created_at,
        reverse=True,
    )
