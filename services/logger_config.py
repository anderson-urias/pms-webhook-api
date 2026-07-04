import contextvars
import json
import logging
from datetime import datetime, timezone

from services.env_config import Config


request_id_ctx = contextvars.ContextVar("request_id", default="-")
hotel_id_ctx = contextvars.ContextVar("hotel_id", default="-")
evento_ctx = contextvars.ContextVar("evento", default="-")


def set_request_id(request_id: str) -> None:
    request_id_ctx.set(request_id)


def set_log_context(
    request_id: str | None = None,
    hotel_id: str | None = None,
    evento: str | None = None,
) -> None:
    if request_id is not None:
        request_id_ctx.set(request_id)
    if hotel_id is not None:
        hotel_id_ctx.set(hotel_id)
    if evento is not None:
        evento_ctx.set(evento)


def clear_log_context() -> None:
    request_id_ctx.set("-")
    hotel_id_ctx.set("-")
    evento_ctx.set("-")


class ContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get()
        record.hotel_id = hotel_id_ctx.get()
        record.evento = evento_ctx.get()
        record.status_code = getattr(record, "status_code", "-")
        record.duration_ms = getattr(record, "duration_ms", "-")
        record.error_type = getattr(record, "error_type", "-")
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        log = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
            "hotel_id": getattr(record, "hotel_id", "-"),
            "evento": getattr(record, "evento", "-"),
            "status_code": getattr(record, "status_code", "-"),
            "duration_ms": getattr(record, "duration_ms", "-"),
            "error_type": getattr(record, "error_type", "-"),
        }
        if record.exc_info:
            log["exception"] = self.formatException(record.exc_info)
        return json.dumps(log, ensure_ascii=False)


def _resolve_log_level(default_level: int) -> int:
    configured = getattr(Config, "LOG_LEVEL", "INFO").upper()
    return getattr(logging, configured, default_level)


def _resolve_formatter() -> logging.Formatter:
    if getattr(Config, "LOG_FORMAT", "json").lower() == "text":
        return logging.Formatter(
            "%(asctime)s | %(levelname)-8s | req=%(request_id)s | hotel=%(hotel_id)s | evento=%(evento)s | status=%(status_code)s | duration_ms=%(duration_ms)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    return JsonFormatter()


def setup_logger(name: str, level=logging.INFO) -> logging.Logger:
    logger = logging.getLogger(name)

    if logger.handlers:
        logger.handlers.clear()

    resolved_level = _resolve_log_level(level)
    logger.setLevel(resolved_level)

    handler = logging.StreamHandler()
    handler.setLevel(resolved_level)
    formatter = _resolve_formatter()
    handler.setFormatter(formatter)
    handler.addFilter(ContextFilter())

    logger.addHandler(handler)
    logger.propagate = False

    return logger
