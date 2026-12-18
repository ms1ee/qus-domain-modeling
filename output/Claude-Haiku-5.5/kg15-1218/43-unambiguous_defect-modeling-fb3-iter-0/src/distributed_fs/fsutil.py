"""Small filesystem helpers: atomic writes and JSON/text reading."""
import hashlib
import json
import os
import tempfile


def read_json(path, default):
    """Read a JSON file, returning default when it is missing or corrupt."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return default
    except ValueError:
        return default


def read_text(path):
    """Read a text file exactly as stored; return None when it does not exist."""
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            return handle.read()
    except FileNotFoundError:
        return None


def write_text_atomic(path, text):
    """Write text to path atomically (temporary file followed by os.replace)."""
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


def write_json_atomic(path, data):
    """Write data as JSON to path atomically."""
    write_text_atomic(path, json.dumps(data, indent=2, sort_keys=True))


def sha256_text(text):
    """SHA-256 hex digest of a text value."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
