"""Small helpers for reading and atomically writing JSON and binary files."""
import json
import os
import time


def read_json(path, default):
    """Load JSON from ``path``; return ``default`` if missing or unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError):
        return default


def write_bytes_atomic(path, data):
    """Write bytes to ``path`` atomically (temp file + rename)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{time.time_ns()}.tmp"
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    os.replace(tmp_path, path)


def write_json(path, data):
    """Serialize ``data`` as JSON and write it atomically to ``path``."""
    payload = json.dumps(data, indent=2, sort_keys=True).encode("utf-8")
    write_bytes_atomic(path, payload)
