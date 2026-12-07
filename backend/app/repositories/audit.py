"""Writing audit events: the permanent record of security-relevant actions."""

import uuid
from typing import Any

from app.core.logging_config import request_id_var
from app.models import AuditEvent
from app.repositories.base import Repository


class AuditEventRepository(Repository[AuditEvent]):
    model = AuditEvent

    async def record(
        self,
        action: str,
        actor_id: uuid.UUID | None = None,
        details: dict[str, Any] | None = None,
        target_type: str | None = None,
        target_id: uuid.UUID | None = None,
    ) -> AuditEvent:
        """Add one event, linked to the current request's ID. Never pass secrets in details.

        target_type and target_id say what the action was done to, e.g. ("document", <its id>).
        """
        return await self.add(
            AuditEvent(
                action=action,
                actor_id=actor_id,
                target_type=target_type,
                target_id=target_id,
                request_id=request_id_var.get(),
                details=details or {},
            )
        )
