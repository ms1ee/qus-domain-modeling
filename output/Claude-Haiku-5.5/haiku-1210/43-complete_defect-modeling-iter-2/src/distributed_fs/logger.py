"""Operation log writer (logs/operations.log)."""
import os
import threading
from dataclasses import dataclass

from distributed_fs import settings
from distributed_fs.settings import now_iso

_LOCK = threading.Lock()


@dataclass
class LogEntry:
    timestamp: str
    user_id: str
    operation_type: str
    target_file: str
    permission_level: str
    result: str

    def to_line(self):
        return " | ".join(
            [
                f"time={self.timestamp}",
                f"user={self.user_id or '-'}",
                f"operation={self.operation_type}",
                f"target={self.target_file or '-'}",
                f"permission={self.permission_level or '-'}",
                f"result={self.result}",
            ]
        )


def record(user_id, operation_type, target_file="-", permission_level="-", result="-"):
    """Append one entry to the operation log and return it."""
    entry = LogEntry(
        timestamp=now_iso(),
        user_id=str(user_id),
        operation_type=operation_type,
        target_file=str(target_file),
        permission_level=str(permission_level),
        result=str(result),
    )
    os.makedirs(settings.LOGS_DIR, exist_ok=True)
    with _LOCK:
        with open(settings.OPERATION_LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(entry.to_line() + "\n")
    return entry
