"""Announcing changes to open browsers over Supabase Realtime Broadcast (ADR 0002).

Events carry Task and Project ids only, never content: a browser that hears one refetches
through the API, which applies the usual access rules. So the channel can be
a public one without leaking anything the API wouldn't show.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Collection

import httpx2

logger = logging.getLogger("task-manager.realtime")

# The browser subscribes to the same topic and event (frontend/lib/live.ts).
TOPIC = "tasks"
EVENT = "changed"


class BroadcastPublisher:
    def __init__(self, supabase_url: str, secret_key: str, timeout: float = 2.0) -> None:
        self._url = f"{supabase_url.rstrip('/')}/realtime/v1/api/broadcast"
        self._headers = {"apikey": secret_key, "Authorization": f"Bearer {secret_key}"}
        self._timeout = timeout

    async def announce(
        self, task_ids: Collection[uuid.UUID], project_ids: Collection[uuid.UUID]
    ) -> None:
        if not task_ids and not project_ids:
            return
        payload = {"task_ids": sorted(map(str, task_ids)), "project_ids": sorted(map(str, project_ids))}
        message = {"topic": TOPIC, "event": EVENT, "payload": payload}
        try:
            async with httpx2.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(self._url, json={"messages": [message]}, headers=self._headers)
                response.raise_for_status()
        except Exception:
            # The write has already committed; a missed announcement only means
            # open browsers see the change on their next refresh, not instantly.
            logger.warning("could not announce changes %s", payload, exc_info=True)
