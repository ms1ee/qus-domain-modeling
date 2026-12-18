"""JSON helpers with atomic writes."""

import copy
import json
import os
import tempfile

from distributed_fs.paths import TEMP_DIR


def read_json(path, default):
    """Read a JSON file; return a copy of `default` if missing or corrupt."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_bytes_atomic(path, data):
    """Write bytes via a temporary file in temp/, then atomically replace `path`."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    os.makedirs(TEMP_DIR, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix="tmp_", suffix=".part", dir=TEMP_DIR)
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


def write_json_atomic(path, obj):
    write_bytes_atomic(path, json.dumps(obj, indent=2, ensure_ascii=False).encode("utf-8"))
