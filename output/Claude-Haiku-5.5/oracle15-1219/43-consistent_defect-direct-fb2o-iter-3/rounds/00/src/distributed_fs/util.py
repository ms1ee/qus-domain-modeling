"""Small helpers for atomic file writes and JSON persistence."""

import copy
import json
import os
import time
import uuid


def atomic_write_text(path, text):
    """Write text to path atomically (temporary file followed by os.replace)."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(tmp_path, path)


def read_text(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def load_json(path, default):
    """Load JSON from path; return a copy of default if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def save_json(path, data):
    atomic_write_text(path, json.dumps(data, indent=2, sort_keys=True))


def now_str():
    return time.strftime("%Y-%m-%d %H:%M:%S")
