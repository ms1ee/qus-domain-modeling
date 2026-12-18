"""JSON and text file helpers with atomic replacement."""
import json
import os


def read_json(path, default=None):
    """Read a JSON file, returning default if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def write_text_atomic(path, text):
    """Write text to path atomically (write temp file, then replace)."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    temp_path = "%s.%d.tmp" % (path, os.getpid())
    with open(temp_path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    os.replace(temp_path, path)


def write_json(path, data):
    """Write data as JSON atomically."""
    write_text_atomic(path, json.dumps(data, indent=2, sort_keys=True))
