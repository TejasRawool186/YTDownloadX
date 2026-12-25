"""Standalone worker loop entrypoint (`python -m packages.worker`)."""

from __future__ import annotations

import logging
import time

from apps.api.db import Base, create_db_engine, create_session_factory
from packages.media_core.config import get_settings
from packages.worker.cleanup import cleanup_expired_media
from packages.worker.executor import process_one_job

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("ytdownloadx.worker")


def main() -> None:
    settings = get_settings()
    settings.media_root.mkdir(parents=True, exist_ok=True)
    engine = create_db_engine(settings)
    Base.metadata.create_all(bind=engine)
    session_factory = create_session_factory(engine)

    logger.info("YTDownloadX V2 worker started (mode=%s)", settings.app_mode)
    ticks = 0
    while True:
        job_id = process_one_job(session_factory, settings)
        ticks += 1
        if ticks % 60 == 0:
            with session_factory() as db:
                cleanup_expired_media(db, settings)
        if not job_id:
            time.sleep(1.0)


if __name__ == "__main__":
    main()
