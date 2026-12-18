"""JSON and atomic file-write helpers."""
import json
import os
import time
import uuid


def read_json(path, default):
    """Read JSON from path; return default when missing or malformed."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return default
    if not text.strip():
        return default
    try:
        return json.loads(text)
    except ValueError:
        return default


def _replace_with_retry(source, target):
    last_error = None
    for _ in range(40):
        try:
            os.replace(source, target)
            return
        except PermissionError as exc:
            last_error = exc
            time.sleep(0.05)
    try:
        os.remove(source)
    except OSError:
        pass
    raise last_error


def write_bytes_atomic(path, data):
    """Write bytes via a temporary file followed by an atomic rename."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = "{}.{}.{}.tmp".format(path, os.getpid(), uuid.uuid4().hex)
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    _replace_with_retry(tmp_path, path)


def write_json_atomic(path, data):
    """Write a JSON document atomically."""
    payload = json.dumps(data, indent=2, sort_keys=True).encode("utf-8")
    write_bytes_atomic(path, payload)
