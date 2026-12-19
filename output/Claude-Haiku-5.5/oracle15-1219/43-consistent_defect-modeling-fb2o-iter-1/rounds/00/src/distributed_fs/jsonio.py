"""Atomic JSON and binary file helpers."""

import json
import os
import tempfile


def read_json(path, default):
    """Read a JSON document, returning default when missing or unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def atomic_write(path, data):
    """Write bytes to path atomically (temporary file followed by replace)."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def write_json(path, value):
    """Serialize value as JSON and write it atomically."""
    atomic_write(path, json.dumps(value, indent=2, sort_keys=True).encode("utf-8"))
