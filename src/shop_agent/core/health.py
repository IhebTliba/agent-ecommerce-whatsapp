"""Vérifie que PostgreSQL et Redis répondent."""
import psycopg
import redis
import structlog

from shop_agent.core.config import Settings, get_settings
from shop_agent.core.logging import setup_logging

log = structlog.get_logger()


def check_postgres(settings: Settings) -> bool:
    try:
        with psycopg.connect(settings.database_url, connect_timeout=3) as conn:
            version = conn.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'").fetchone()
        log.info("postgres_ok", pgvector=version[0] if version else None)
        return version is not None
    except psycopg.Error as exc:
        log.error("postgres_ko", error=str(exc))
        return False


def check_redis(settings: Settings) -> bool:
    try:
        redis.Redis.from_url(settings.redis_url, socket_timeout=3).ping()
        log.info("redis_ok")
        return True
    except redis.RedisError as exc:
        log.error("redis_ko", error=str(exc))
        return False


if __name__ == "__main__":
    settings = get_settings()
    setup_logging(settings.log_level, json_logs=settings.app_env == "prod")
    structlog.contextvars.bind_contextvars(app_env=settings.app_env)
    log.info("config_chargee", postgres_password=settings.postgres_password)
    ok = check_postgres(settings) and check_redis(settings)
    raise SystemExit(0 if ok else 1)