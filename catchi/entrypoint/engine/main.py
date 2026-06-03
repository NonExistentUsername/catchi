from __future__ import annotations

import asyncio
import logging
import signal
import sys

from catchi.entrypoint.engine.deps import build_worker


def _configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stdout,
        format="%(asctime)s %(levelname)-5s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


async def main() -> None:
    _configure_logging()
    logger = logging.getLogger("catchi.engine")
    logger.info("engine bootstrap")
    worker = build_worker()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, worker.request_stop)

    try:
        await worker.run()
    finally:
        logger.info("engine shutdown")


if __name__ == "__main__":
    asyncio.run(main())
