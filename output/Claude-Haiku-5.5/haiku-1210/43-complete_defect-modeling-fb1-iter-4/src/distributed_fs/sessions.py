"""Shared session store (temp/sessions.json) used by all client processes."""
import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.config import read_json, write_json
from distributed_fs.errors import FSError
from distributed_fs.locks import resource_lock

_LOCK_NAME = "sessions"
_BUSY = "Session store is busy. Please retry later."


def _pid_alive(pid):
    """Best-effort liveness check (only performed on POSIX systems)."""
    if os.name != "posix" or not isinstance(pid, int) or pid <= 0:
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def _load():
    return read_json(paths.SESSIONS_FILE, {})


def _save(data):
    write_json(paths.SESSIONS_FILE, data)


def _live(data):
    return {sid: rec for sid, rec in data.items() if _pid_alive(rec.get("pid"))}


def add_session(username, client_id, max_clients):
    """Register a new online session; return its session_id."""
    with resource_lock(_LOCK_NAME, wait_seconds=5.0, busy_message=_BUSY):
        data = _live(_load())
        if any(rec.get("client_id") == client_id for rec in data.values()):
            _save(data)
            raise FSError("This client is already logged in.")
        if len(data) >= max_clients:
            _save(data)
            raise FSError("Maximum number of clients reached.")
        session_id = uuid.uuid4().hex
        data[session_id] = {
            "session_id": session_id,
            "client_id": client_id,
            "username": username,
            "login_status": "online",
            "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "pid": os.getpid(),
        }
        _save(data)
        return session_id


def get_session(session_id):
    """Return the session record for ``session_id`` or None.

    A session stays valid while it is present in the shared store; liveness
    pruning only happens when a new login is registered.
    """
    if not session_id:
        return None
    return _load().get(session_id)


def remove_session(session_id):
    """Remove a session; return True if it existed."""
    with resource_lock(_LOCK_NAME, wait_seconds=5.0, busy_message=_BUSY):
        data = _load()
        existed = data.pop(session_id, None) is not None
        _save(data)
        return existed


def list_sessions():
    """Return all live session records."""
    return list(_live(_load()).values())
