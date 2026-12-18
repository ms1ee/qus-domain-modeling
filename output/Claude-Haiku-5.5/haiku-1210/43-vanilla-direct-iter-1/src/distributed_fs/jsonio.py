"""Atomic file helpers and JSON persistence."""
import copy
import json
import os
import tempfile

from distributed_fs.paths import TEMP_DIR


def load_json(path, default):
    """Load JSON from path, returning a copy of default if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def atomic_write_bytes(path, data):
    """Write bytes atomically: write to a temp file in temp/, then replace."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    os.makedirs(TEMP_DIR, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=TEMP_DIR, prefix="tmp_", suffix=".part")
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


def atomic_write_text(path, text):
    atomic_write_bytes(path, text.encode("utf-8"))


def save_json(path, data):
    atomic_write_text(path, json.dumps(data, indent=2, sort_keys=True) + "\n")
