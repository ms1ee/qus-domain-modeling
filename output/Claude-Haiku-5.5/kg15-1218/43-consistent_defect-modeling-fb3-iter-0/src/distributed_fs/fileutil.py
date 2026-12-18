"""Small helpers for JSON and atomic file I/O."""
import json
import os
import tempfile

TMP_PREFIX = ".tmp_"


def read_json(path, default):
    """Read a JSON file, returning default when it is missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def write_json_atomic(path, data):
    """Write data as JSON atomically."""
    text = json.dumps(data, indent=2, sort_keys=True)
    write_bytes_atomic(path, text.encode("utf-8"))


def read_bytes(path):
    """Read a whole file as bytes."""
    with open(path, "rb") as handle:
        return handle.read()


def write_bytes_atomic(path, data):
    """Write bytes to a file atomically using a temporary file and rename."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=TMP_PREFIX)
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
