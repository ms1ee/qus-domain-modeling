"""Helpers for reading and atomically writing JSON and binary files."""

import copy
import json
import os
import time
import uuid


def read_json(path, default):
    """Return the parsed JSON content of path, or a copy of default on failure."""
    fallback = copy.deepcopy(default)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return fallback


def write_bytes_atomic(path, data):
    """Write data to path atomically (temporary file followed by replace)."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    tmp_path = os.path.join(
        directory, f".{os.path.basename(path)}.{uuid.uuid4().hex}.tmp"
    )
    try:
        with open(tmp_path, "wb") as fh:
            fh.write(data)
        for attempt in range(20):
            try:
                os.replace(tmp_path, path)
                return
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.05)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def write_json(path, data):
    """Serialize data as JSON and write it atomically."""
    payload = json.dumps(data, indent=2, sort_keys=True).encode("utf-8")
    write_bytes_atomic(path, payload)
