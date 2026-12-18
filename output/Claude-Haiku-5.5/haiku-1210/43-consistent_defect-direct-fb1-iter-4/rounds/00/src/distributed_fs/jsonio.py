"""Atomic text and JSON file helpers."""
import json
import os
import tempfile


def read_text(path):
    """Return the file content, or None if it cannot be read."""
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            return handle.read()
    except OSError:
        return None


def save_text(path, text):
    """Write text atomically (temporary file followed by os.replace)."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp_", dir=directory)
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
    """Load JSON from a file, returning default if missing or invalid."""
    text = read_text(path)
    if text is None:
        return default
    try:
        return json.loads(text)
    except ValueError:
        return default


def save_json(path, data):
    """Save data as JSON atomically."""
    save_text(path, json.dumps(data, indent=2, sort_keys=True))
