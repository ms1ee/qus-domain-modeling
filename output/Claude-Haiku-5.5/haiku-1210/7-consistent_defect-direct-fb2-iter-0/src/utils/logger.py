"""Append-only operation log for battle actions."""

import os
import time

from utils.config import PROJECT_ROOT

LOG_PATH = os.path.join(PROJECT_ROOT, "data", "operations.log")


def log_operation(message, path=None):
    """Append a timestamped line to the operation log. Failures are silently ignored."""
    target = path or LOG_PATH
    try:
        os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(f"{stamp}\t{message}\n")
    except OSError:
        pass
