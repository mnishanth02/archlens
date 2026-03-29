"""
Shared Pydantic response/request models.

E9 applied: HealthReadyResponse uses nested checks shape with WorkerStatus.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class HealthLiveResponse(BaseModel):
    status: str


class WorkerStatus(BaseModel):
    status: str
    observed_at: str | None = None
    stale_after_seconds: int


class HealthChecks(BaseModel):
    database: str
    worker: WorkerStatus


class HealthReadyResponse(BaseModel):
    status: str
    checks: HealthChecks


class AuthTokenRequest(BaseModel):
    token: str


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class AuthMeResponse(BaseModel):
    authenticated: bool
    subject: str

    model_config = ConfigDict(from_attributes=True)
