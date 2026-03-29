"""
Shared token authentication scaffold.

Phase 0 uses a shared app token (ARCHLENS_APP_TOKEN) with constant-time comparison.
JWT issuance is deferred to a future phase.
"""
from __future__ import annotations

import hmac

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from archlens.core.config import get_settings

bearer_scheme = HTTPBearer(auto_error=False)


def verify_token(token: str) -> str:
    settings = get_settings()
    expected_token = settings.app_token.get_secret_value()

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token",
        )

    if not hmac.compare_digest(token, expected_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid bearer token",
        )

    return "mvp-admin"


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),  # noqa: B008
) -> str:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header",
        )

    if credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication scheme",
        )

    return verify_token(credentials.credentials)
