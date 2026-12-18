"""Small helpers for reading and atomically writing JSON / binary files."""
import copy
import json
import os
import tempfile
import time


def read_json(path, default):
    """Read JSON from path. Returns a deep copy of default if missing or unreadable."""
    for attempt in range(5):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                return json.load(handle)
        except FileNotFoundError:
            break
        except (OSError, ValueError):
            # Another process may be replacing the file; retry briefly.
            time.sleep(0.02 * (attempt + 1))
    return copy.deepcopy(default)


def write_bytes_atomic(path, data):
    """Write bytes to path atomically (temporary file followed by os.replace)."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp_", dir=directory)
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


def write_json(path, obj):
    """Serialize obj as JSON and write it atomically."""
    payload = json.dumps(obj, indent=2, sort_keys=True).encode("utf-8")
    write_bytes_atomic(path, payload)
