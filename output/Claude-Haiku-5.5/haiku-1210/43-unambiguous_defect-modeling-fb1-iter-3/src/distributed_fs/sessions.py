"""Shared session registry stored in temp/sessions.json.

Each client process registers one session. Sessions whose owning process
no longer exists are pruned automatically.
"""
import os
import time
import uuid
from contextlib import contextmanager

from distributed_fs import config_store, paths
from distributed_fs.errors import FSError
from distributed_fs.locks import FileLock

LOCK_RESOURCE = "sessions"
LOCK_WAIT = 5.0


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        # Signal probing is unsafe on Windows; rely on logout/exit cleanup.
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


def _load():
    data = config_store.read_json(paths.SESSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def _save(data):
    config_store.write_json(paths.SESSIONS_FILE, data)


@contextmanager
def _guard():
    lock = FileLock(LOCK_RESOURCE)
    if not lock.acquire(wait=LOCK_WAIT):
        raise FSError("Session store is busy, please retry later.")
    try:
        yield
    finally:
        lock.release()


def _prune(data):
    return {
        sid: rec for sid, rec in data.items()
        if isinstance(rec, dict) and _pid_alive(rec.get("pid"))
    }


def register(username, max_clients):
    """Register a new session. Returns (session_id, client_id)."""
    with _guard():
        data = _prune(_load())
        if len(data) >= int(max_clients):
            _save(data)
            raise FSError("Maximum number of clients reached.")
        session_id = uuid.uuid4().hex
        pid = os.getpid()
        record = {
            "client_id": f"client_{pid}",
            "username": username,
            "pid": pid,
            "login_status": "online",
            "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        data[session_id] = record
        _save(data)
    return session_id, record["client_id"]


def get(session_id):
    """Return the session record for session_id or raise FSError."""
    data = _load()
    record = data.get(session_id) if session_id else None
    if not isinstance(record, dict):
        raise FSError("Not logged in. Please login first.")
    return dict(record, session_id=session_id)


def remove(session_id):
    with _guard():
        data = _load()
        data.pop(session_id, None)
        _save(data)


def list_active():
    """Return all active session records (stale ones are pruned)."""
    with _guard():
        data = _prune(_load())
        _save(data)
    return [dict(rec, session_id=sid) for sid, rec in data.items()]
