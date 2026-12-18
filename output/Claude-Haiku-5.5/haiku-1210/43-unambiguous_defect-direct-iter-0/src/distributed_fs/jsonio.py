"""Small helpers for reading and atomically writing JSON files."""

import copy
import json
import os
import time
import uuid


def read_json(path, default=None):
    """Return parsed JSON content, or a copy of default if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write data as JSON (temporary file followed by os.replace)."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp = f"{path}.{uuid.uuid4().hex}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
        last_error = None
        for _ in range(5):
            try:
                os.replace(tmp, path)
                return
            except PermissionError as exc:
                last_error = exc
                time.sleep(0.05)
        raise last_error
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
