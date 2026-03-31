"""
Integration tests for worker stale-job recovery.

Verifies that ``recover_stale_jobs()`` correctly resets scan jobs and repo
statuses that have been stuck in "running" state beyond the stale threshold.

Requires a running PostgreSQL instance (CI provides this via services).
"""
from __future__ import annotations

import datetime as dt

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from archlens.db.models import ScanJob, ScanRepoStatus
from archlens.services.worker import STALE_THRESHOLD_MINUTES, recover_stale_jobs


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def _stale_timestamp() -> dt.datetime:
    """Return a timestamp that is older than the stale threshold."""
    return _utcnow() - dt.timedelta(minutes=STALE_THRESHOLD_MINUTES + 5)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def seeded_stale_job(db_session: AsyncSession) -> str:
    """Insert a scan_job in 'running' state with a stale updated_at.

    Returns the scan_job id.
    """
    stale_time = _stale_timestamp()
    job = ScanJob(
        id="scan-stale000001",
        name="stale-recovery-test",
        status="running",
        trigger_type="manual",
        parameters={},
        total_repos=1,
        scanned=0,
        failed=0,
        error_log=[],
        created_at=stale_time,
        updated_at=stale_time,
    )
    db_session.add(job)

    repo_status = ScanRepoStatus(
        id="reposta00000001",
        scan_job_id="scan-stale000001",
        repo_id="PROJ/stale-repo",
        project_key="PROJ",
        repo_slug="stale-repo",
        repo_name="stale-repo",
        branch="main",
        status="running",
        retries=0,
        warnings=[],
        created_at=stale_time,
        updated_at=stale_time,
    )
    db_session.add(repo_status)
    await db_session.commit()
    return job.id


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestWorkerRecovery:
    """Verify stale-job recovery transitions."""

    @pytest.mark.asyncio
    async def test_stale_scan_job_is_reset(
        self, db_session: AsyncSession, seeded_stale_job: str
    ) -> None:
        """A scan_job stuck in 'running' beyond the threshold is reset to 'queued'."""
        await recover_stale_jobs(db_session)

        result = await db_session.execute(
            select(ScanJob).where(ScanJob.id == seeded_stale_job)
        )
        job = result.scalar_one()
        assert job.status in ("queued", "failed"), (
            f"Expected stale job to be reset, got status={job.status}"
        )

    @pytest.mark.asyncio
    async def test_stale_repo_status_is_reset(
        self, db_session: AsyncSession, seeded_stale_job: str
    ) -> None:
        """Repo statuses under a stale job are also reset."""
        await recover_stale_jobs(db_session)

        result = await db_session.execute(
            select(ScanRepoStatus).where(
                ScanRepoStatus.scan_job_id == seeded_stale_job
            )
        )
        repo = result.scalar_one()
        assert repo.status in ("queued", "failed"), (
            f"Expected repo status to be reset, got status={repo.status}"
        )

    @pytest.mark.asyncio
    async def test_non_stale_job_is_untouched(
        self, db_session: AsyncSession
    ) -> None:
        """A recently-updated 'running' job should NOT be reset."""
        now = _utcnow()
        job = ScanJob(
            id="scan-fresh00001",
            name="fresh-job",
            status="running",
            trigger_type="manual",
            parameters={},
            total_repos=1,
            scanned=0,
            failed=0,
            error_log=[],
            created_at=now,
            updated_at=now,
        )
        db_session.add(job)
        await db_session.commit()

        await recover_stale_jobs(db_session)

        result = await db_session.execute(
            select(ScanJob).where(ScanJob.id == "scan-fresh00001")
        )
        refreshed = result.scalar_one()
        assert refreshed.status == "running", (
            "Fresh running job should not be touched by recovery"
        )
