"""Journaux structurés : lisibles en développement, en JSON en production."""
import logging
import sys

import structlog


def setup_logging(level: str = "INFO", json_logs: bool = True) -> None:
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level)
    renderer = structlog.processors.JSONRenderer() if json_logs else structlog.dev.ConsoleRenderer()
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,      # ajoute le contexte (conversation_id…)
            structlog.processors.add_log_level,           # "level": "info"
            structlog.processors.TimeStamper(fmt="iso"),  # "timestamp": "2026-12-29T11:50:00Z"
            structlog.processors.format_exc_info,         # détail des erreurs
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level)),
        cache_logger_on_first_use=True,
    )
    # Les bibliothèques HTTP ne journalisent que les avertissements : nos journaux suffisent
    for noisy in ("httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)