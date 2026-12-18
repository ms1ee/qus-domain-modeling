"""Atomic JSON and text file helpers."""

import copy
import json
import os
import tempfile
import time


def _replace(src, dst):
    """os.replace with short retries (Windows may briefly lock files)."""
    for _ in range(20):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            time.sleep(0.05)
    os.replace(src, dst)


def _silent_remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def write_text_atomic(path, content):
    """Write text to a file atomically (temporary file + replace)."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp_", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        _replace(tmp, path)
    except BaseException:
        _silent_remove(tmp)
        raise


def read_json(path, default):
    """Read a JSON file; return a copy of default if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Write data as JSON atomically."""
    write_text_atomic(path, json.dumps(data, indent=2, sort_keys=True))
