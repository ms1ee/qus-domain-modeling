"""Atomic JSON read/write helpers used for shared state files."""
import copy
import json
import os
import threading
import time


def read_json(path, default):
    """Return parsed JSON from path, or a copy of default if missing or invalid."""
    fallback = copy.deepcopy(default)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return fallback


def write_json(path, data):
    """Write JSON atomically using a temporary file followed by os.replace."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    for _ in range(5):
        try:
            os.replace(tmp_path, path)
            return
        except PermissionError:
            time.sleep(0.02)
    os.replace(tmp_path, path)
