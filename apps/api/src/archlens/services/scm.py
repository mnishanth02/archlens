from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True, frozen=True)
class Project:
    id: str
    key: str
    name: str
    description: str | None = None


@dataclass(slots=True, frozen=True)
class Repo:
    id: str
    key: str
    slug: str
    name: str
    description: str | None = None
    default_branch: str | None = None


class SCMError(Exception):
    """Base exception for source control connector failures."""


class SCMConfigurationError(SCMError):
    """Raised when local SCM configuration is missing or invalid."""


class SCMAuthenticationError(SCMError):
    """Raised when upstream SCM authentication fails."""


class SCMNetworkError(SCMError):
    """Raised when upstream SCM network calls fail."""


class SCMSslError(SCMError):
    """Raised when SSL verification fails for SCM requests."""


class SCMNotFoundError(SCMError):
    """Raised when an SCM resource cannot be found."""


class SCMCloneError(SCMError):
    """Raised when a repository clone operation fails."""


class SCMConnector(ABC):
    @abstractmethod
    async def authenticate(self) -> None:
        """Verify that the configured connector can reach the SCM provider."""

    @abstractmethod
    async def list_projects(
        self,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[Project], int]:
        """Return a page of projects and the translated total count."""

    @abstractmethod
    async def list_repos(
        self,
        project_key: str,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[Repo], int]:
        """Return a page of repositories for a project and the translated total count."""

    @abstractmethod
    async def clone_repo(
        self,
        project_key: str,
        repo_slug: str,
        destination: Path,
        branch: str | None = None,
    ) -> None:
        """Clone a repository into the destination path."""
