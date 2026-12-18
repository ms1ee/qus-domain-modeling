"""Shared helpers: errors, validation, JSON and atomic text I/O."""
import hashlib
import json
import os
import re
import shutil
import time
import uuid


class FSError(Exception):
    """User-visible failure. The message is printed as-is."""


_NAME_RE = re.compile(r"[A-Za-z0-9._-]{1,100}")


def validate_file_name(name):
    """Ensure a file name is a safe, simple identifier."""
    if not isinstance(name, str) or not _NAME_RE.fullmatch(name) or name.startswith("."):
        raise FSError("Invalid file name.")
    return name


def now_str():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def checksum(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as fh:
        return fh.read()


def write_text_atomic(path, text):
    """Write text to a temporary file and atomically move it into place."""
    try:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        tmp = os.path.join(directory, f".{os.path.basename(path)}.{uuid.uuid4().hex}.tmp")
        with open(tmp, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
    except OSError as exc:
        raise FSError(f"Unable to write {os.path.basename(path)}: {exc}")
    last_error = None
    for _ in range(40):
        try:
            os.replace(tmp, path)
            return
        except PermissionError as exc:
            last_error = exc
            time.sleep(0.05)
    try:
        os.remove(tmp)
    except OSError:
        pass
    raise FSError(f"Unable to write {os.path.basename(path)}: {last_error}")


def read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    write_text_atomic(path, json.dumps(data, indent=2, sort_keys=True))


def remove_path(path):
    """Remove a file or directory tree if it exists; never raises."""
    try:
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        elif os.path.lexists(path):
            os.remove(path)
    except OSError:
        pass
