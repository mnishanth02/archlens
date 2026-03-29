"""
Worker entry point — heartbeat loop.

Writes a heartbeat timestamp to app_settings(key='worker_heartbeat') as JSONB.
E4 applied: includes if __name__ == "__main__" guard.
E8 applied: value stored as {"timestamp": "..."} dict.
"""
from __future__ import annotations

import asyncio
import signal
from datetime import UTC, datetime

from archlens.core.config import get_settings
from archlens.core.db import SessionLocal, dispose_engine
from archlens.core.logging import configure_logging, get_logger
from archlens.db.models import AppSetting


async def write_heartbeat() -> None:
    timestamp = datetime.now(UTC).isoformat()
    value_dict = {"timestamp": timestamp}

    async with SessionLocal() as session:
        existing = await session.get(AppSetting, "worker_heartbeat")
        if existing is None:
            session.add(
                AppSetting(
                    key="worker_heartbeat",
                    value=value_dict,
                    is_encrypted=False,
                )
            )
        else:
            existing.value = value_dict

        await session.commit()


async def run_worker() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger(__name__)

    stop_event = asyncio.Event()

    def handle_shutdown() -> None:
        logger.info("worker_shutdown_requested")
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, handle_shutdown)
        except NotImplementedError:
            # Windows compatibility fallback
            signal.signal(sig, lambda *_args: handle_shutdown())

    logger.info("worker_starting")
    await write_heartbeat()

    while not stop_event.is_set():
        await asyncio.sleep(settings.worker_heartbeat_interval_sec)
        await write_heartbeat()
        logger.info("worker_heartbeat_written")

    logger.info("worker_stopping")
    await dispose_engine()


def main() -> None:
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
