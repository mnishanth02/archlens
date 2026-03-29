"""
Worker entry point — full scan worker with heartbeat, job claiming, and APScheduler.

E4 applied: includes if __name__ == "__main__" guard.
E8 applied: heartbeat value stored as {"timestamp": "..."} dict.
"""
from __future__ import annotations

import asyncio
import signal

from archlens.core.config import get_settings
from archlens.core.db import dispose_engine
from archlens.core.logging import configure_logging, get_logger
from archlens.services.sse import ScanEventBus
from archlens.services.worker import run_worker_loop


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

    event_bus = ScanEventBus()
    logger.info("worker_starting")

    try:
        await run_worker_loop(stop_event, event_bus)
    finally:
        await dispose_engine()


def main() -> None:
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
