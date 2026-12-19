"""Shared helpers: JSON persistence, timestamps and file name validation."""
import copy
import json
import os
import time

from distributed_fs.errors import ProxyError

MAX_NAME_LENGTH = 128
_INVALID_CHARS = set('/\\:*?"<>|\x00')


def now_str():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def read_json(path, default):
    """Read a JSON file; return a copy of default when missing or unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write data as JSON."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def make_file_id(owner, file_name):
    """Unique file identifier in the form {owner_id}_{file_name}."""
    return f"{owner}_{file_name}"


def validate_file_name(file_name):
    if (not file_name or len(file_name) > MAX_NAME_LENGTH or file_name in (".", "..")
            or file_name.endswith(".tmp") or file_name.strip() != file_name
            or any(ch in _INVALID_CHARS for ch in file_name)):
        raise ProxyError("Invalid file name.")
