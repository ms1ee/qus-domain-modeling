"""Atomic JSON read/write helpers used for all shared state files."""

import copy
import json
import os
import tempfile


def read_json(path, default):
    """Return the parsed JSON content of path, or a copy of default if unavailable."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return copy.deepcopy(default)
    except (json.JSONDecodeError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically replace path with the JSON serialization of data."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
        os.replace(temp_path, path)
    except BaseException:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise
