"""Generic helpers: validation, hashing, atomic JSON storage and directory cleanup."""

import copy
import hashlib
import json
import os
import re
import shutil
import threading
import time

_NAME_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}")


def valid_file_name(name):
    """Return True if the name is a safe, simple file name."""
    return isinstance(name, str) and _NAME_RE.fullmatch(name) is not None


def sanitize(name):
    """Map arbitrary text to a filesystem-safe token."""
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(name))


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def load_json(path, default):
    """Load JSON from path; return a copy of default when missing or corrupt."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def _replace_with_retry(src, dst):
    last_error = None
    for _ in range(20):
        try:
            os.replace(src, dst)
            return
        except PermissionError as exc:
            last_error = exc
            time.sleep(0.05)
    raise last_error


def atomic_write_bytes(path, data):
    """Write bytes atomically (temp file + replace), creating parent directories."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp_path, "wb") as fh:
        fh.write(data)
    _replace_with_retry(tmp_path, path)


def save_json(path, data):
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    atomic_write_bytes(path, text.encode("utf-8"))


def clear_directory(path):
    """Delete all contents of a directory but keep the directory itself."""
    if not os.path.isdir(path):
        return
    for entry in os.listdir(path):
        full = os.path.join(path, entry)
        try:
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full, ignore_errors=True)
            else:
                os.remove(full)
        except OSError:
            pass
