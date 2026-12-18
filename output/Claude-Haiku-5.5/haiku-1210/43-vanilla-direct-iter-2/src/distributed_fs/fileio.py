"""Atomic file and JSON helpers."""

import copy
import json
import os
import tempfile


def write_text_atomic(path, text):
    """Write text to path atomically (temp file + os.replace), creating directories."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def load_json(path, default):
    """Load JSON from path; return a deep copy of default if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def save_json(path, data):
    """Save data as JSON atomically."""
    write_text_atomic(path, json.dumps(data, indent=2, sort_keys=True))
