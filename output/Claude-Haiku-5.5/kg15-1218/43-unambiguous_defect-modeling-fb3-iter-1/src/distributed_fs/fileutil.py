"""Helpers for JSON/text persistence, checksums and file name validation."""
import hashlib
import json
import os
import re
import tempfile

from distributed_fs.errors import DFSError

_FILE_NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.\-]{0,127}")


def validate_file_name(name):
    """Reject names that could escape a directory or collide with temp files."""
    if (not isinstance(name, str) or not _FILE_NAME_PATTERN.fullmatch(name)
            or ".." in name):
        raise DFSError("Invalid file name. Use letters, digits, '_', '-' and '.', "
                       "starting with a letter or digit.")
    return name


def write_text_atomic(path, content):
    """Write text via a temporary file and atomic rename."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp_", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def write_json_atomic(path, data):
    """Serialise data as JSON and write it atomically."""
    write_text_atomic(path, json.dumps(data, indent=2, sort_keys=True))


def read_json(path, default):
    """Read JSON; return default if the file is missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def read_text(path):
    """Read text; return None if the file cannot be read."""
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            return handle.read()
    except (OSError, UnicodeDecodeError):
        return None


def checksum(text):
    """SHA-256 hex digest of a UTF-8 text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
