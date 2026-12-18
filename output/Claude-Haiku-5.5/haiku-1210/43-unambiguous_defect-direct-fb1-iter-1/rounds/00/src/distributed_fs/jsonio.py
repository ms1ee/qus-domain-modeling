"""Atomic JSON / binary file helpers used for all shared state."""

import json
import os
import tempfile
import time


def read_json(path, default):
    """Read a JSON document; return default when missing or malformed."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return default
    if not text.strip():
        return default
    try:
        return json.loads(text)
    except ValueError:
        return default


def _replace(source, destination):
    last_error = None
    for _ in range(20):
        try:
            os.replace(source, destination)
            return
        except PermissionError as exc:
            last_error = exc
            time.sleep(0.05)
    raise last_error


def write_bytes(path, data):
    """Atomically write bytes to path (write to temp file, then rename)."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
        _replace(tmp_path, path)
    except BaseException:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def write_json(path, data):
    """Atomically write a JSON document."""
    payload = json.dumps(data, indent=2, sort_keys=True).encode("utf-8")
    write_bytes(path, payload)
