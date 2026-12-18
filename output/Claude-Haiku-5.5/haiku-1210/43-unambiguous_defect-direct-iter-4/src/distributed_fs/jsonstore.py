"""Small helpers for reading and atomically writing JSON files."""

import copy
import json
import os
import time


def read_json(path, default):
    """Return the parsed JSON content of path, or a copy of default if unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json_atomic(path, data):
    """Write data as JSON to path. The file is replaced atomically."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = "%s.%d.%d.tmp" % (path, os.getpid(), time.time_ns())
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)
