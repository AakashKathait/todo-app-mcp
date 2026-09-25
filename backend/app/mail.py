"""Invitation emails, sent by Supabase Auth.

Supabase's invite email carries a sign-in link, so following it both lets the
invitee in and proves they own the address the Invitation names. Someone who
already has a login (they tried to sign up before being invited) gets a
sign-in-link email instead, since Supabase won't invite an existing user.
"""

from __future__ import annotations

import httpx2

from app.context import EmailNotSent


class SupabaseMailer:
    def __init__(self, supabase_url: str, secret_key: str, timeout: float = 10.0) -> None:
        self._auth = f"{supabase_url.rstrip('/')}/auth/v1"
        self._headers = {"apikey": secret_key, "Authorization": f"Bearer {secret_key}"}
        self._timeout = timeout

    async def send_invitation(self, email: str) -> None:
        async with httpx2.AsyncClient(timeout=self._timeout, headers=self._headers) as client:
            try:
                response = await client.post(f"{self._auth}/invite", json={"email": email})
                if response.status_code == 422 and "email_exists" in response.text:
                    response = await client.post(f"{self._auth}/otp", json={"email": email, "create_user": False})
            except httpx2.HTTPError as exc:
                raise EmailNotSent(f"couldn't reach Supabase Auth: {exc}") from exc

        if response.is_error:
            raise EmailNotSent(f"Supabase Auth answered {response.status_code}: {response.text[:200]}")
