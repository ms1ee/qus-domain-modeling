"""Shared helpers: user-facing errors, name validation, JSON and atomic file I/O, hashing."""
import hashlib
import json
import os
import re
import time
import uuid


class FSError(Exception):
    """An error whose message is shown to the user unchanged."""


_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def validate_name(name):
    """Validate a file name (no path separators, no traversal)."""
    if not isinstance(name, str) or not _NAME_RE.match(name) or name in (".", ".."):
        raise FSError("Invalid file name.")
    return name


def now_str():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def new_id():
    return uuid.uuid4().hex


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def write_bytes_atomic(path, data):
    """Write bytes to a temporary file and atomically move it into place."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = "%s.%d.%s.tmp" % (path, os.getpid(), new_id())
    try:
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def write_json(path, data):
    write_bytes_atomic(path, json.dumps(data, indent=2, sort_keys=True).encode("utf-8"))
