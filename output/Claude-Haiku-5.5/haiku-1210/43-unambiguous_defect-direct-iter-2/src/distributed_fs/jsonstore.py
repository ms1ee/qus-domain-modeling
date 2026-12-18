"""Atomic text and JSON file helpers."""

import copy
import json
import os
import tempfile


def read_json(path, default):
    """Return the parsed JSON at path, or a copy of default if unavailable."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def read_text(path):
    """Read a text file byte-exactly (no newline translation)."""
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return handle.read()


def atomic_write_text(path, text):
    """Write text to path atomically (temp file + os.replace)."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_", suffix=".part")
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


def write_json(path, data):
    """Write data as JSON to path atomically."""
    atomic_write_text(path, json.dumps(data, indent=2, sort_keys=True))
