import json
import logging
import logging.config
from datetime import UTC, datetime
from typing import Any, Literal

LogFormat = Literal["text", "pretty", "json"]

# uvicorn writes through these loggers; routing them here keeps one format for the whole server
_SERVER_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access", "dkoi")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str)


def logging_config(log_format: LogFormat) -> dict[str, Any]:
    """A logging.config.dictConfig mapping for the server, also passed to uvicorn as its log_config."""
    formatters: dict[str, Any] = {
        "text": {"format": "%(levelname)s:     %(name)s: %(message)s"},
        "json": {"()": JsonFormatter},
    }
    if log_format == "pretty":
        handler: dict[str, Any] = {"class": "rich.logging.RichHandler", "rich_tracebacks": True}
    else:
        handler = {"class": "logging.StreamHandler", "formatter": log_format, "stream": "ext://sys.stderr"}
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": formatters,
        "handlers": {"default": handler},
        "loggers": {name: {"handlers": ["default"], "level": "INFO", "propagate": False} for name in _SERVER_LOGGERS},
    }


def configure_logging(log_format: LogFormat) -> dict[str, Any]:
    config = logging_config(log_format)
    logging.config.dictConfig(config)
    return config
