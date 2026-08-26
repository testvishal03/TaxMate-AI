import json
import logging
from typing import Any

logger = logging.getLogger("taxmate")


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")


def log_event(event: str, **identifiers: Any) -> None:
    # Callers must only pass non-sensitive identifiers; never tokens, PANs, or document text.
    logger.info(json.dumps({"event": event, **identifiers}, default=str))

