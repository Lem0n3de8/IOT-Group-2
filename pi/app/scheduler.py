"""Periodic jobs. The only place that knows about time-driven work; services stay plain and testable.

Jobs run in a worker thread (services are synchronous), failures are logged and never stop the loop, and a slow
job delays only its own next run.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

log = logging.getLogger(__name__)


async def every(seconds: float, job: Callable[[], object], name: str) -> None:
    while True:
        try:
            await asyncio.to_thread(job)
        except Exception:
            log.exception("job %s failed, will retry in %ss", name, seconds)
        await asyncio.sleep(seconds)
