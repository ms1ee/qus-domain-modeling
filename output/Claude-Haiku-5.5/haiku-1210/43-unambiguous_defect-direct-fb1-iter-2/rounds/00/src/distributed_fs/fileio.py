"""JSON and byte-level helpers with atomic replacement of files."""
import copy
import json
import os
import tempfile
import time


def read_json(path, default):
    """Return the parsed JSON content of ``path`` or a copy of ``default``."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_bytes_atomic(path, data):
    """Write ``data`` to ``path`` through a temporary file and an atomic replace."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        _replace_with_retry(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def write_json_atomic(path, data):
    """Serialize ``data`` as JSON and write it atomically to ``path``."""
    payload = json.dumps(data, indent=2, sort_keys=True).encode("utf-8")
    write_bytes_atomic(path, payload)


def _replace_with_retry(src, dst):
    for attempt in range(10):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.05)
