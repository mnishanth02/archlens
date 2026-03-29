"""Pydantic schemas for scan lifecycle endpoints."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RepoRef(BaseModel):
    """Explicit single-repo reference in a scan create request."""

    project_key: str
    slug: str


class ScanOptions(BaseModel):
    include_ai_summary: bool = False
    max_parallel_repos: int = Field(default=4, ge=1, le=16)


class ScanCreateRequest(BaseModel):
    name: str | None = None
    project_keys: list[str] = Field(default_factory=list)
    repos: list[RepoRef] = Field(default_factory=list)
    branch: str | None = None
    options: ScanOptions = Field(default_factory=ScanOptions)

    @model_validator(mode="after")
    def check_at_least_one_source(self) -> "ScanCreateRequest":
        if not self.project_keys and not self.repos:
            raise ValueError("at least one of project_keys or repos must be provided")
        return self


class ScanSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str | None
    status: str
    trigger_type: str
    total_repos: int
    scanned: int
    failed: int
    created_at: datetime
    updated_at: datetime


class ScanDetail(ScanSummary):
    parameters: dict[str, Any]
    error_log: list[dict[str, Any]]


class ScanRepoStatusItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    repo_id: str
    project_key: str
    repo_slug: str
    repo_name: str
    branch: str | None
    status: str
    warnings: list[str]
    retries: int
    started_at: datetime | None
    completed_at: datetime | None
    error_msg: str | None


class PaginatedScans(BaseModel):
    items: list[ScanSummary]
    page: int
    page_size: int
    total: int


class PaginatedRepoStatuses(BaseModel):
    items: list[ScanRepoStatusItem]
    page: int
    page_size: int
    total: int


class RetryRequest(BaseModel):
    mode: Literal["failed_only"] = "failed_only"


class ScanEvent(BaseModel):
    event_type: str
    scan_id: str
    data: dict[str, Any]
