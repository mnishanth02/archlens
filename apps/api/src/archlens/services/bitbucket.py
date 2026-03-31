from __future__ import annotations

import asyncio
import ipaddress
import os
import re
import socket
import ssl
import stat
import tempfile
from asyncio.subprocess import PIPE
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse, urlsplit, urlunsplit

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.ext.asyncio import AsyncSession

from archlens.core.config import get_settings
from archlens.core.logging import get_logger
from archlens.db.models import AppSetting
from archlens.services.scm import (
    Project,
    Repo,
    SCMAuthenticationError,
    SCMCloneError,
    SCMConfigurationError,
    SCMConnector,
    SCMNetworkError,
    SCMNotFoundError,
    SCMSslError,
)

logger = get_logger(__name__)

BITBUCKET_CONFIG_KEY = "bitbucket_config"
SCAN_SCHEDULE_KEY = "scan_schedule"


def _validate_url_not_private(url: str) -> None:
    """Reject URLs pointing to private/internal IP ranges to prevent SSRF."""
    if get_settings().allow_private_urls:
        return

    parsed = urlparse(url)
    hostname = parsed.hostname
    if not hostname:
        raise ValueError(f"Invalid URL: {url}")

    if hostname in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
        raise ValueError(f"URL points to localhost: {url}")

    try:
        addr_infos = socket.getaddrinfo(hostname, None)
        for _, _, _, _, sockaddr in addr_infos:
            ip = ipaddress.ip_address(sockaddr[0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                raise ValueError(f"URL resolves to private/reserved address {ip}: {url}")
    except socket.gaierror:
        pass  # DNS resolution failed, allow (might be internal DNS)


class BitbucketDCConnector(SCMConnector):
    def __init__(
        self,
        base_url: str,
        username: str,
        pat: str,
        verify_ssl: bool = True,
    ) -> None:
        normalized_base_url = base_url.strip().rstrip("/")
        normalized_username = username.strip()
        normalized_pat = pat.strip()

        if not normalized_base_url:
            raise SCMConfigurationError("Bitbucket base URL is required")
        if not normalized_username:
            raise SCMConfigurationError("Bitbucket username is required")
        if not normalized_pat:
            raise SCMConfigurationError("Bitbucket PAT is required")

        _validate_url_not_private(normalized_base_url)

        self._base_url = normalized_base_url
        self._username = normalized_username
        self._pat = normalized_pat
        self._verify_ssl = verify_ssl
        self._timeout = httpx.Timeout(15.0)
        self._server_version: str | None = None

    @property
    def server_version(self) -> str | None:
        return self._server_version

    async def authenticate(self) -> None:
        payload = await self._request_json("GET", "/rest/api/1.0/application-properties")
        self._server_version = self._extract_server_version(payload)

    async def list_projects(
        self,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[Project], int]:
        params = self._pagination_params(page, page_size)
        payload = await self._request_json(
            "GET",
            "/rest/api/1.0/projects",
            params=params,
        )
        values = self._extract_values(payload)
        items = [self._map_project(value) for value in values]
        total = self._translate_total(payload, start=params["start"], item_count=len(values))
        return items, total

    async def list_repos(
        self,
        project_key: str,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[Repo], int]:
        normalized_project_key = project_key.strip().upper()
        if not normalized_project_key:
            raise SCMConfigurationError("Bitbucket project key is required")

        params = self._pagination_params(page, page_size)
        payload = await self._request_json(
            "GET",
            f"/rest/api/1.0/projects/{quote(normalized_project_key, safe='')}/repos",
            params=params,
        )
        values = self._extract_values(payload)
        items: list[Repo] = []
        for value in values:
            items.append(await self._map_repo(normalized_project_key, value))

        total = self._translate_total(payload, start=params["start"], item_count=len(values))
        return items, total

    async def clone_repo(
        self,
        project_key: str,
        repo_slug: str,
        destination: Path,
        branch: str | None = None,
    ) -> None:
        normalized_project_key = project_key.strip().upper()
        normalized_repo_slug = repo_slug.strip()
        if not normalized_project_key:
            raise SCMConfigurationError("Bitbucket project key is required")
        if not normalized_repo_slug:
            raise SCMConfigurationError("Bitbucket repository slug is required")

        effective_branch = branch.strip() if branch and branch.strip() else None
        if effective_branch is None:
            try:
                effective_branch = await self._fetch_default_branch(
                    normalized_project_key,
                    normalized_repo_slug,
                )
            except SCMNotFoundError:
                effective_branch = None

        destination.parent.mkdir(parents=True, exist_ok=True)
        command = ["git", "clone", "--depth", "1", "--single-branch"]
        if effective_branch is not None:
            command.extend(["--branch", effective_branch])

        clone_url = self._build_clone_url(normalized_project_key, normalized_repo_slug)
        command.extend([clone_url, str(destination)])

        askpass_path: str | None = None
        try:
            askpass_fd, askpass_path = tempfile.mkstemp(
                suffix=".bat" if os.name == "nt" else ".sh",
            )
            with os.fdopen(askpass_fd, "w") as askpass_file:
                if os.name == "nt":
                    askpass_file.write(f"@echo {self._pat}\n")
                else:
                    askpass_file.write(f"#!/bin/sh\necho '{self._pat}'\n")

            if os.name != "nt":
                os.chmod(askpass_path, stat.S_IRWXU)

            env = {**os.environ, "GIT_ASKPASS": askpass_path, "GIT_TERMINAL_PROMPT": "0"}

            process = await asyncio.create_subprocess_exec(
                *command,
                stdout=PIPE,
                stderr=PIPE,
                env=env,
            )
            stdout, stderr = await process.communicate()
        finally:
            if askpass_path is not None:
                try:
                    os.unlink(askpass_path)
                except OSError:
                    pass

        if process.returncode == 0:
            return

        stderr_text = stderr.decode("utf-8", errors="replace").strip()
        stdout_text = stdout.decode("utf-8", errors="replace").strip()
        message = stderr_text or stdout_text or "git clone failed"
        raise SCMCloneError(self._sanitize_git_output(message))

    async def _request_json(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, int] | None = None,
    ) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(
                base_url=self._base_url,
                auth=httpx.BasicAuth(self._username, self._pat),
                verify=self._verify_ssl,
                timeout=self._timeout,
                headers={"Accept": "application/json"},
            ) as client:
                response = await client.request(method, path, params=params)
        except httpx.TimeoutException as exc:
            logger.warning("bitbucket_request_timeout", path=path)
            raise SCMNetworkError("Timed out while connecting to Bitbucket") from exc
        except httpx.TransportError as exc:
            logger.warning("bitbucket_request_transport_error", path=path, error=str(exc))
            if self._is_ssl_error(exc):
                raise SCMSslError("SSL verification failed while connecting to Bitbucket") from exc
            raise SCMNetworkError("Unable to connect to Bitbucket") from exc

        self._raise_for_status(response)

        try:
            payload = response.json()
        except ValueError as exc:
            logger.warning("bitbucket_invalid_json", path=path)
            raise SCMNetworkError("Bitbucket returned invalid JSON") from exc

        if not isinstance(payload, dict):
            raise SCMNetworkError("Bitbucket returned an unexpected response")

        return payload

    def _raise_for_status(self, response: httpx.Response) -> None:
        if response.status_code in {401, 403}:
            raise SCMAuthenticationError("Bitbucket authentication failed")
        if response.status_code == 404:
            raise SCMNotFoundError("Bitbucket resource not found")
        if response.is_error:
            logger.warning(
                "bitbucket_request_failed",
                status_code=response.status_code,
                path=str(response.request.url.path),
            )
            raise SCMNetworkError("Bitbucket request failed")

    @staticmethod
    def _pagination_params(page: int, page_size: int) -> dict[str, int]:
        if page < 1 or page_size < 1:
            raise SCMConfigurationError("Pagination values must be positive")

        return {
            "start": (page - 1) * page_size,
            "limit": page_size,
        }

    @staticmethod
    def _extract_values(payload: dict[str, Any]) -> list[dict[str, Any]]:
        values = payload.get("values")
        if not isinstance(values, list):
            return []
        return [value for value in values if isinstance(value, dict)]

    @staticmethod
    def _translate_total(
        payload: dict[str, Any],
        *,
        start: int,
        item_count: int,
    ) -> int:
        explicit_total = payload.get("total")
        if isinstance(explicit_total, int):
            return explicit_total

        if payload.get("isLastPage") is True:
            return start + item_count

        next_page_start = payload.get("nextPageStart")
        if isinstance(next_page_start, int):
            return max(start + item_count, next_page_start)

        return start + item_count

    @staticmethod
    def _extract_server_version(payload: dict[str, Any]) -> str | None:
        version = (
            payload.get("version")
            or payload.get("displayVersion")
            or payload.get("buildVersion")
        )
        if version is None:
            return None
        return str(version)

    @staticmethod
    def _map_project(payload: dict[str, Any]) -> Project:
        description = payload.get("description")
        return Project(
            id=str(payload.get("id", "")),
            key=str(payload.get("key", "")).strip().upper(),
            name=str(payload.get("name", "")).strip(),
            description=str(description).strip() if description is not None else None,
        )

    async def _map_repo(self, project_key: str, payload: dict[str, Any]) -> Repo:
        repo_project_key = project_key
        project_payload = payload.get("project")
        if isinstance(project_payload, dict):
            repo_project_key = str(project_payload.get("key", project_key)).strip().upper()

        description = payload.get("description")
        default_branch = self._extract_default_branch(payload)
        repo_slug = str(payload.get("slug", "")).strip()
        if default_branch is None and repo_slug:
            try:
                default_branch = await self._fetch_default_branch(repo_project_key, repo_slug)
            except SCMNotFoundError:
                default_branch = None

        return Repo(
            id=str(payload.get("id", "")),
            key=repo_project_key,
            slug=repo_slug,
            name=str(payload.get("name", "")).strip(),
            description=str(description).strip() if description is not None else None,
            default_branch=default_branch,
        )

    @staticmethod
    def _extract_default_branch(payload: dict[str, Any]) -> str | None:
        default_branch = payload.get("defaultBranch")
        if isinstance(default_branch, dict):
            display_id = default_branch.get("displayId") or default_branch.get("id")
            if display_id is not None:
                return str(display_id).strip()
        if isinstance(default_branch, str):
            stripped_branch = default_branch.strip()
            return stripped_branch or None
        return None

    async def _fetch_default_branch(self, project_key: str, repo_slug: str) -> str | None:
        payload = await self._request_json(
            "GET",
            "/rest/api/1.0/projects/"
            f"{quote(project_key, safe='')}/repos/{quote(repo_slug, safe='')}/default-branch",
        )
        display_id = payload.get("displayId") or payload.get("id")
        if display_id is None:
            return None
        return str(display_id).strip() or None

    def _build_clone_url(self, project_key: str, repo_slug: str) -> str:
        parts = urlsplit(self._base_url)
        netloc = f"{quote(self._username, safe='')}@{parts.netloc}"
        path_prefix = parts.path.rstrip("/")
        clone_path = (
            f"{path_prefix}/scm/{quote(project_key, safe='')}/{quote(repo_slug, safe='')}.git"
        )
        return urlunsplit((parts.scheme, netloc, clone_path, "", ""))

    def _sanitize_git_output(self, text: str) -> str:
        sanitized = text.replace(self._pat, "***")
        sanitized = sanitized.replace(quote(self._pat, safe=""), "***")
        return re.sub(r"://([^:@/]+):([^@]+)@", r"://\1:***@", sanitized)

    @staticmethod
    def _is_ssl_error(exc: httpx.TransportError) -> bool:
        message = str(exc).upper()
        if "SSL" in message or "CERTIFICATE" in message:
            return True
        cause = exc.__cause__
        return isinstance(cause, ssl.SSLError)


def _encrypt_pat(pat: str) -> str:
    raw_pat = pat.strip()
    if not raw_pat:
        raise SCMConfigurationError("Bitbucket PAT is required")

    key = get_settings().settings_encryption_key.get_secret_value()
    encrypted = Fernet(key).encrypt(raw_pat.encode("utf-8"))
    return encrypted.decode("utf-8")


def _decrypt_pat(encrypted_pat: str) -> str:
    token = encrypted_pat.strip()
    if not token:
        raise SCMConfigurationError("Stored Bitbucket PAT is invalid")

    key = get_settings().settings_encryption_key.get_secret_value()
    try:
        decrypted = Fernet(key).decrypt(token.encode("utf-8"))
    except InvalidToken as exc:
        raise SCMConfigurationError("Stored Bitbucket PAT could not be decrypted") from exc

    return decrypted.decode("utf-8")


def mask_pat(pat: str | None) -> str:
    if pat is None:
        return ""

    stripped_pat = pat.strip()
    if not stripped_pat:
        return ""

    return f"****{stripped_pat[-4:]}" if len(stripped_pat) >= 4 else "****"


async def load_bitbucket_config(session: AsyncSession) -> dict[str, Any] | None:
    setting = await session.get(AppSetting, BITBUCKET_CONFIG_KEY)
    if setting is None:
        return None
    if not isinstance(setting.value, dict):
        raise SCMConfigurationError("Stored Bitbucket settings are invalid")
    return dict(setting.value)


async def save_bitbucket_config(
    session: AsyncSession,
    *,
    base_url: str,
    username: str,
    pat: str | None,
    verify_ssl: bool,
) -> dict[str, Any]:
    existing_setting = await session.get(AppSetting, BITBUCKET_CONFIG_KEY)
    existing_value = existing_setting.value if existing_setting is not None else {}
    if not isinstance(existing_value, dict):
        raise SCMConfigurationError("Stored Bitbucket settings are invalid")

    normalized_base_url = base_url.strip().rstrip("/")
    _validate_url_not_private(normalized_base_url)
    normalized_username = username.strip()
    raw_pat = pat.strip() if pat is not None else None
    if raw_pat == "":
        raw_pat = None

    effective_encrypted_pat = existing_value.get("pat")
    if effective_encrypted_pat is not None and not isinstance(effective_encrypted_pat, str):
        raise SCMConfigurationError("Stored Bitbucket PAT is invalid")
    if raw_pat is not None:
        effective_encrypted_pat = _encrypt_pat(raw_pat)

    value: dict[str, Any] = {
        "base_url": normalized_base_url,
        "username": normalized_username,
        "verify_ssl": verify_ssl,
    }
    if isinstance(effective_encrypted_pat, str) and effective_encrypted_pat:
        value["pat"] = effective_encrypted_pat

    if existing_setting is None:
        session.add(
            AppSetting(
                key=BITBUCKET_CONFIG_KEY,
                value=value,
                is_encrypted="pat" in value,
            )
        )
    else:
        existing_setting.value = value
        existing_setting.is_encrypted = "pat" in value

    await session.commit()
    return value


async def get_bitbucket_connector(session: AsyncSession) -> BitbucketDCConnector:
    config = await load_bitbucket_config(session)
    if config is None:
        raise SCMConfigurationError("Bitbucket settings are not configured")

    encrypted_pat = config.get("pat")
    if not isinstance(encrypted_pat, str) or not encrypted_pat.strip():
        raise SCMConfigurationError("Bitbucket PAT is not configured")

    base_url = str(config.get("base_url", ""))
    username = str(config.get("username", ""))
    verify_ssl = bool(config.get("verify_ssl", True))
    pat = _decrypt_pat(encrypted_pat)
    return BitbucketDCConnector(
        base_url=base_url,
        username=username,
        pat=pat,
        verify_ssl=verify_ssl,
    )


async def bootstrap_bitbucket_settings(session: AsyncSession) -> None:
    if await session.get(AppSetting, BITBUCKET_CONFIG_KEY) is not None:
        return

    settings = get_settings()
    base_url = settings.bitbucket_base_url.strip() if settings.bitbucket_base_url else None
    username = settings.bitbucket_username.strip() if settings.bitbucket_username else None
    pat = settings.bitbucket_pat.get_secret_value().strip() if settings.bitbucket_pat else None

    has_any_bitbucket_setting = any((base_url, username, pat))
    has_complete_bitbucket_setting = all((base_url, username, pat))
    should_commit = False

    if has_complete_bitbucket_setting:
        assert base_url is not None and username is not None and pat is not None
        session.add(
            AppSetting(
                key=BITBUCKET_CONFIG_KEY,
                value={
                    "base_url": base_url.rstrip("/"),
                    "username": username,
                    "pat": _encrypt_pat(pat),
                    "verify_ssl": settings.bitbucket_verify_ssl,
                },
                is_encrypted=True,
            )
        )
        should_commit = True
        logger.info("bitbucket_settings_bootstrapped")
    elif has_any_bitbucket_setting:
        logger.warning("bitbucket_settings_bootstrap_skipped", reason="partial_bitbucket_config")

    if settings.scan_schedule_cron and await session.get(AppSetting, SCAN_SCHEDULE_KEY) is None:
        session.add(
            AppSetting(
                key=SCAN_SCHEDULE_KEY,
                value={"cron": settings.scan_schedule_cron},
                is_encrypted=False,
            )
        )
        should_commit = True

    if should_commit:
        await session.commit()
