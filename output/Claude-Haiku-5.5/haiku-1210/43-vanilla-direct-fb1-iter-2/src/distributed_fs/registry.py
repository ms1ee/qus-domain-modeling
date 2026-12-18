"""Shared state stored in JSON files: file index, permissions, sessions,
and operation queues. All read-modify-write updates are serialized with a
registry lock so that multiple client processes stay consistent.
"""

import os
import re
import time
import uuid
from contextlib import contextmanager

from distributed_fs.errors import FSError, InvalidArgument
from distributed_fs.locking import FileLock
from distributed_fs.paths import SERVERS_DIR, TEMP_DIR
from distributed_fs.settings import PERMISSION_LEVELS, PERMISSIONS_FILE, read_json, write_json

INDEX_FILE = os.path.join(SERVERS_DIR, "metadata.json")
SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def is_valid_file_name(name):
    return isinstance(name, str) and _NAME_RE.match(name) is not None


def validate_file_name(name):
    if not is_valid_file_name(name):
        raise InvalidArgument(
            "Invalid file name. Use letters, digits, '.', '_' or '-' (max 128 characters)."
        )


def make_file_id(owner, name):
    return f"{owner}_{name}"


@contextmanager
def registry_lock(timeout=10.0):
    lock = FileLock("registry", owner="registry")
    if not lock.acquire(wait_timeout=timeout):
        raise FSError("System busy, please retry later.")
    try:
        yield
    finally:
        lock.release()


# ---------------------------------------------------------------- file index

def load_index():
    data = read_json(INDEX_FILE, {"files": {}})
    files = data.get("files", {}) if isinstance(data, dict) else {}
    return files if isinstance(files, dict) else {}


def modify_index(fn):
    """Run fn(files) under the registry lock and persist the index afterwards."""
    with registry_lock():
        data = read_json(INDEX_FILE, {"files": {}})
        if not isinstance(data, dict):
            data = {"files": {}}
        files = data.setdefault("files", {})
        result = fn(files)
        write_json(INDEX_FILE, {"files": files})
    return result


def resolve_file(username, file_name):
    """Map a user-visible name to (file_id, metadata).

    The current user's own file takes precedence; otherwise another user's
    file with the same name is used. Returns (None, None) if not found.
    """
    index = load_index()
    own = make_file_id(username, file_name)
    if own in index:
        return own, index[own]
    matches = sorted(fid for fid, meta in index.items() if meta.get("name") == file_name)
    if matches:
        return matches[0], index[matches[0]]
    return None, None


# ---------------------------------------------------------------- permissions

def load_permissions():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def modify_permissions(fn):
    with registry_lock():
        data = read_json(PERMISSIONS_FILE, {})
        if not isinstance(data, dict):
            data = {}
        result = fn(data)
        write_json(PERMISSIONS_FILE, data)
    return result


def get_permission(file_id, meta):
    level = load_permissions().get(file_id)
    if level in PERMISSION_LEVELS:
        return level
    fallback = meta.get("permission", "private") if isinstance(meta, dict) else "private"
    return fallback if fallback in PERMISSION_LEVELS else "private"


# ------------------------------------------------------------------ sessions

def pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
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


def _load_sessions():
    data = read_json(SESSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def _alive_sessions(sessions):
    return {sid: info for sid, info in sessions.items() if pid_alive(info.get("pid"))}


def register_session(username, client_id, max_clients, pid):
    """Create a session if capacity allows. Returns session_id or None."""
    with registry_lock():
        sessions = _alive_sessions(_load_sessions())
        if len(sessions) >= max_clients:
            write_json(SESSIONS_FILE, sessions)
            return None
        session_id = uuid.uuid4().hex
        sessions[session_id] = {
            "session_id": session_id,
            "username": username,
            "client_id": client_id,
            "pid": pid,
            "status": "online",
            "login_time": time.time(),
        }
        write_json(SESSIONS_FILE, sessions)
        return session_id


def remove_session(session_id):
    with registry_lock():
        sessions = _load_sessions()
        sessions.pop(session_id, None)
        write_json(SESSIONS_FILE, sessions)


def get_session(session_id):
    if not session_id:
        return None
    info = _alive_sessions(_load_sessions()).get(session_id)
    return info


def list_sessions():
    return list(_alive_sessions(_load_sessions()).values())


# ------------------------------------------------------------ operation queue

def queue_path(file_id):
    return os.path.join(TEMP_DIR, f"queue_{file_id}.json")


def enqueue(file_id, client_id, operation):
    entry_id = uuid.uuid4().hex
    with registry_lock():
        path = queue_path(file_id)
        entries = read_json(path, [])
        if not isinstance(entries, list):
            entries = []
        entries.append(
            {
                "entry_id": entry_id,
                "client_id": client_id,
                "operation": operation,
                "timestamp": time.time(),
                "status": "waiting",
            }
        )
        write_json(path, entries)
    return entry_id


def set_queue_status(file_id, entry_id, status):
    with registry_lock():
        path = queue_path(file_id)
        entries = read_json(path, [])
        if not isinstance(entries, list):
            return
        for entry in entries:
            if entry.get("entry_id") == entry_id:
                entry["status"] = status
                entry["updated"] = time.time()
        write_json(path, entries)
