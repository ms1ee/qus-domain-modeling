"""Shared helpers: JSON persistence, atomic writes, hashing and timestamps."""
import copy
import hashlib
import json
import os
import time


def now_text():
    """Return the current local time as 'YYYY-MM-DD HH:MM:SS'."""
    return time.strftime("%Y-%m-%d %H:%M:%S")


def sha256_bytes(data):
    """Return the hex SHA-256 digest of bytes."""
    return hashlib.sha256(data).hexdigest()


def load_json(path, default):
    """Load JSON from path; return a copy of default if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def atomic_write_bytes(path, data):
    """Write bytes to path atomically (temporary file followed by replace)."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{time.time_ns()}.tmp"
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    last_error = None
    for _ in range(40):
        try:
            os.replace(tmp_path, path)
            return
        except PermissionError as error:
            last_error = error
            time.sleep(0.025)
    try:
        os.remove(tmp_path)
    except OSError:
        pass
    raise last_error


def save_json(path, data):
    """Save data as JSON atomically."""
    payload = json.dumps(data, indent=2, sort_keys=True).encode("utf-8")
    atomic_write_bytes(path, payload)
