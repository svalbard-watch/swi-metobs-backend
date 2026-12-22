"""Log level of the API, read from the LOG_LEVEL environment variable."""

import os
import sys

from loguru import logger

DEFAULT_LOG_LEVEL = "INFO"


def configure_logging(level: str | None = None) -> str:
    """Send loguru's output to stderr from `level` up and return the level used.

    `level` defaults to the LOG_LEVEL environment variable, then to INFO. An unknown level
    falls back to INFO with a warning, so a typo never keeps the API from starting.
    """
    wanted = (
        (level if level is not None else os.getenv("LOG_LEVEL", "")).strip().upper()
    )
    unknown = None
    if not wanted:
        wanted = DEFAULT_LOG_LEVEL
    else:
        try:
            logger.level(wanted)
        except ValueError:
            unknown, wanted = wanted, DEFAULT_LOG_LEVEL

    logger.remove()
    logger.add(sys.stderr, level=wanted)
    if unknown:
        logger.warning(
            "Unknown LOG_LEVEL {!r}: logging from {} up", unknown, DEFAULT_LOG_LEVEL
        )
    return wanted
