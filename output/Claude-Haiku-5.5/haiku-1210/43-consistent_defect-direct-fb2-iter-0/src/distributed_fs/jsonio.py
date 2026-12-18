"""Atomic JSON and binary file helpers."""

import json
import os
import tempfile


def write_bytes_atomic(path, data):
    """Write bytes to path atomically using a temporary file and os.replace."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_")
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


def read_json(path, default):
    """Read a JSON file; return a copy of default if missing or invalid."""
    if not os.path.exists(path):
        return _copy_default(default)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return _copy_default(default)


def write_json(path, data):
    """Write data as indented JSON atomically."""
    text = json.dumps(data, indent=2, ensure_ascii=False)
    write_bytes_atomic(path, text.encode("utf-8"))


def _copy_default(default):
    if isinstance(default, dict):
        return dict(default)
    if isinstance(default, list):
        return list(default)
    return default
