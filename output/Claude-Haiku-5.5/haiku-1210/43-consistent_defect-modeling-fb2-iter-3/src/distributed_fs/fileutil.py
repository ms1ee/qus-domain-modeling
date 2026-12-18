"""Small helpers for JSON persistence, atomic writes and directory cleanup."""
import copy
import json
import os
import shutil
import tempfile

from distributed_fs import paths


def read_json(path, default):
    """Read a JSON file, returning a copy of default if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def atomic_write_bytes(path, data):
    """Write bytes to path atomically using a temporary file in temp/."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    os.makedirs(paths.TEMP_DIR, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=paths.TEMP_DIR, prefix="tmp_")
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
    atomic_write_bytes(path, json.dumps(obj, indent=2, sort_keys=True).encode("utf-8"))


def remove_path(path):
    """Remove a file or directory tree, ignoring errors."""
    try:
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path, ignore_errors=True)
        elif os.path.lexists(path):
            os.remove(path)
    except OSError:
        pass


def clear_directory(path):
    """Delete all entries inside a directory but keep the directory itself."""
    if not os.path.isdir(path):
        return
    for name in os.listdir(path):
        remove_path(os.path.join(path, name))
