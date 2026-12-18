"""Low-level file helpers: atomic writes, JSON helpers, checksums and process checks."""

import hashlib
import json
import os
import tempfile


def read_json(path, default):
    """Read a JSON file; return ``default`` if it is missing or unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def read_bytes(path):
    """Read a whole file as bytes."""
    with open(path, "rb") as handle:
        return handle.read()


def write_bytes_atomic(path, data):
    """Write bytes to ``path`` atomically (temp file + os.replace)."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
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
    """Serialize ``data`` as JSON and write it atomically."""
    write_bytes_atomic(path, json.dumps(data, indent=2, sort_keys=True).encode("utf-8"))


def checksum(data):
    """SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


def pid_alive(pid):
    """Best-effort check whether a process id is still running."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        # Signal 0 is not a safe liveness probe on Windows; assume alive.
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True
