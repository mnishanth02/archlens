"""
Docker healthcheck script for the worker process.

Exit code 0 => healthy, 1 => unhealthy.
E4 applied: includes if __name__ == "__main__" guard.
E8 applied: reads heartbeat from JSONB dict value.
"""
from __future__ import annotations

import asyncio
import sys
from datetime import UTC, datetime

from archlens.core.config import get_settings
from archlens.core.db import SessionLocal, dispose_engine
from archlens.db.models import AppSetting


async def check_worker_health() -> int:
    settings = get_settings()

    try:
        async with SessionLocal() as session:
            setting = await session.get(AppSetting, "worker_heartbeat")
            if setting is None:
                return 1

            heartbeat_str = (
                setting.value.get("timestamp") if isinstance(setting.value, dict) else None
            )
            if not heartbeat_str:
                return 1

            heartbeat = datetime.fromisoformat(heartbeat_str)
            age_seconds = (datetime.now(UTC) - heartbeat).total_seconds()

            return 0 if age_seconds <= settings.ready_heartbeat_ttl_sec else 1
    except Exception:
        return 1
    finally:
        await dispose_engine()


def main() -> None:
    raise SystemExit(asyncio.run(check_worker_health()))


if __name__ == "__main__":
    main()
