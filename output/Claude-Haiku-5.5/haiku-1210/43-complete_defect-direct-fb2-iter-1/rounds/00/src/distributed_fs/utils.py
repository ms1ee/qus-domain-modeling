"""Small helpers: JSON persistence, timestamps and name sanitising."""
import json
import os
import time


def read_json(path, default):
    """Read a JSON file; return default if it is missing or malformed."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    """Atomically write data as JSON to path."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def timestamp():
    """Return the current local time as a readable string."""
    return time.strftime("%Y-%m-%d %H:%M:%S")


def safe_name(text):
    """Turn arbitrary text into a string usable as a file name."""
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in str(text))
