"""Shared helpers: error type, validation, hashing and atomic JSON file I/O."""
import copy
import datetime
import hashlib
import json
import os
import re
import time

DEFAULT_OPERATION_TIMEOUT = 30
LOCK_WAIT_SECONDS = 10
BUSY_FILE_MESSAGE = "File is being written by another process, please retry later."
MAX_FILE_NAME_LENGTH = 255

_UNSAFE_RESOURCE_CHARS = re.compile(r"[^A-Za-z0-9_.-]")


class FSError(Exception):
    """User-facing error. The message is printed to the user as-is."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


def validate_file_name(file_name):
    """Reject only names that are empty, unsafe as a single path component, or too long."""
    if (not isinstance(file_name, str)
            or not file_name.strip()
            or len(file_name) > MAX_FILE_NAME_LENGTH
            or "/" in file_name
            or "\\" in file_name
            or os.sep in file_name
            or (os.altsep and os.altsep in file_name)
            or file_name in (".", "..")
            or "\x00" in file_name):
        raise FSError("Invalid file name.")
    return file_name


def make_file_id(owner, file_name):
    """File identifier in the {owner_id}_{file_name} format."""
    return f"{owner}_{file_name}"


def now_iso():
    return datetime.datetime.now().isoformat(timespec="seconds")


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def safe_resource_name(resource):
    return _UNSAFE_RESOURCE_CHARS.sub("_", str(resource))


def atomic_write_bytes(path, data):
    """Write bytes to a temporary file and atomically move it into place."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{time.time_ns()}.tmp"
    try:
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)
    except OSError:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    payload = json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
    atomic_write_bytes(path, payload)
