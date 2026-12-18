"""Operation logging to logs/system.log."""
import os

from .common import now_str
from .paths import LOGS_DIR, SYSTEM_LOG_FILE


def log_event(user_id, operation, target, result, permission=None, detail=None):
    """Append one audit line: time, user, operation, target, permission, result."""
    fields = [
        now_str(),
        f"user={user_id or '-'}",
        f"operation={operation}",
        f"target={target or '-'}",
    ]
    if permission is not None:
        fields.append(f"permission={permission}")
    if detail:
        fields.append(f"detail={str(detail).replace(chr(10), ' ')}")
    fields.append(f"result={result}")
    line = " | ".join(fields) + "\n"
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(SYSTEM_LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(line)
    except OSError:
        pass
