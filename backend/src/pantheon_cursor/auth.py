from __future__ import annotations

import hmac

from fastapi import Header, HTTPException, Request, status


async def require_proxy_secret(
    request: Request, authorization: str | None = Header(default=None)
) -> None:
    expected: str = request.app.state.settings.proxy_secret
    supplied = ""
    if authorization and authorization.lower().startswith("bearer "):
        supplied = authorization[7:]
    if not supplied:
        supplied = request.headers.get("x-pantheon-proxy-secret", "")
    if not hmac.compare_digest(supplied, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="invalid proxy secret")
