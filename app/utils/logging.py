"""
PII-safe query logging.
Logs NL queries, generated SQL, and result metadata only.
Never logs raw result rows.
"""
import logging
import time
from dataclasses import dataclass, field


@dataclass
class QueryLog:
    session_id: str
    user_query: str
    intent: str = ""
    generated_sql: str = ""
    execution_success: bool = False
    row_count: int = 0
    latency_ms: float = 0.0
    error: str = ""
    retries: int = 0
    timestamp: float = field(default_factory=time.time)


class QueryLogger:
    def __init__(self, log_level: str = "INFO"):
        self.logger = logging.getLogger("nl2sql")
        self.logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))

        if not self.logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter(
                "%(asctime)s [%(levelname)s] %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)

        self._logs: list[QueryLog] = []

    def log_query(self, entry: QueryLog):
        self._logs.append(entry)
        self.logger.info(
            "session=%s intent=%s success=%s rows=%d latency=%.0fms retries=%d query='%s'",
            entry.session_id,
            entry.intent,
            entry.execution_success,
            entry.row_count,
            entry.latency_ms,
            entry.retries,
            entry.user_query[:100],
        )
        if entry.error:
            self.logger.warning("session=%s error=%s", entry.session_id, entry.error[:200])

    def get_recent(self, limit: int = 50) -> list[QueryLog]:
        return self._logs[-limit:]
