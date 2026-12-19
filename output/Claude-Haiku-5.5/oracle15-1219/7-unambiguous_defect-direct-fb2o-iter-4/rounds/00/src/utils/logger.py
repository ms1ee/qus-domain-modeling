"""Operation log helper: formats entries and appends them to a log file."""
from __future__ import annotations

import os
import time

from utils.config import OPERATION_LOG_PATH


def record_operation(message, path=OPERATION_LOG_PATH):
    """Format a log line, append it to the file (if a path is given) and return it."""
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {message}"
    if path:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass
    return line
