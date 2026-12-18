"""Small helpers for reading and atomically writing JSON files."""

import copy
import json
import os
import time


def read_json(path, default=None):
    """Read a JSON file, returning a copy of default if it is missing or invalid."""
    fallback = copy.deepcopy(default)
    if not os.path.isfile(path):
        return fallback
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return fallback


def write_json(path, data):
    """Write JSON atomically using a temporary file followed by a replace."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    last_error = None
    for _ in range(5):
        try:
            os.replace(tmp_path, path)
            return
        except PermissionError as exc:
            last_error = exc
            time.sleep(0.05)
    raise last_error
