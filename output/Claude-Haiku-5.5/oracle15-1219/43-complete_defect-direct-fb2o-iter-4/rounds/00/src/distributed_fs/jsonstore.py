"""Small helpers for reading and atomically writing JSON files."""
import json
import os


def load_json(path, default):
    """Load JSON from path; return default when missing or unreadable."""
    if not os.path.isfile(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    """Write JSON atomically (write to a temporary file, then replace)."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
        handle.flush()
    os.replace(tmp_path, path)
