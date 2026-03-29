from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


class BitbucketConfigBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    base_url: HttpUrl
    username: str = Field(min_length=1)
    verify_ssl: bool = True

    @field_validator("base_url", mode="before")
    @classmethod
    def normalize_base_url(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().rstrip("/")
        return value


class BitbucketConfigCreate(BitbucketConfigBase):
    pat: str = Field(min_length=1)


class BitbucketConfigUpdate(BitbucketConfigBase):
    pat: str | None = None


class BitbucketConfigRead(BitbucketConfigBase):
    pat_masked: str


class BitbucketTestRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    base_url: HttpUrl
    username: str = Field(min_length=1)
    pat: str = Field(min_length=1)
    verify_ssl: bool = True

    @field_validator("base_url", mode="before")
    @classmethod
    def normalize_base_url(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().rstrip("/")
        return value


class BitbucketTestResponse(BaseModel):
    success: bool
    server_version: str | None = None
    error: str | None = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    key: str
    name: str
    description: str | None = None


class RepoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    key: str
    slug: str
    name: str
    description: str | None = None
    default_branch: str | None = None


class PaginatedProjects(BaseModel):
    items: list[ProjectOut]
    page: int
    page_size: int
    total: int


class PaginatedRepos(BaseModel):
    items: list[RepoOut]
    page: int
    page_size: int
    total: int
