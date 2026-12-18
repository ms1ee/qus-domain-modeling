"""Small helpers: hashing, JSON persistence, timestamps, name sanitizing."""

import copy
import hashlib
import json
import os
import time


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path, default):
    """Read a JSON file; return a copy of default when missing or malformed."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json_atomic(path, data):
    """Write JSON through a temporary file and atomically replace the target."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{time.time_ns()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(tmp_path, path)


def now_str():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def safe_lock_name(name):
    """Turn an arbitrary resource name into a safe file name fragment."""
    return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in name)
