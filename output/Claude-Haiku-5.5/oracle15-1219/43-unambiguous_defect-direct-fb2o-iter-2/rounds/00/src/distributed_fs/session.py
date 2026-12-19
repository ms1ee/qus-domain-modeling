"""User authentication and the shared session file (temp/sessions.json)."""

import hmac
import os
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.locking import ResourceLock
from distributed_fs.paths import DEFAULT_USERS, SESSIONS_FILE, USERS_FILE, read_json, write_json


def authenticate(username, password):
    """Check username/password against config/users.json."""
    data = read_json(USERS_FILE, {"users": DEFAULT_USERS})
    users = data.get("users", {}) if isinstance(data, dict) else {}
    if not isinstance(users, dict):
        return False
    record = users.get(username)
    if not isinstance(record, dict):
        return False
    stored = record.get("password")
    if not isinstance(stored, str) or password is None:
        return False
    return hmac.compare_digest(stored.encode("utf-8"), str(password).encode("utf-8"))


def pid_is_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if pid == os.getpid():
        return True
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


def _live_sessions(sessions):
    return {
        sid: info
        for sid, info in sessions.items()
        if isinstance(info, dict) and pid_is_alive(info.get("pid"))
    }


def register_session(username, max_clients):
    """Create a session. Returns (session_id, client_id)."""
    lock = ResourceLock("sessions")
    if not lock.acquire(wait=30):
        raise FSError("System is busy. Please retry later.")
    try:
        sessions = _live_sessions(_load_sessions())
        if len(sessions) >= max_clients:
            raise FSError("Maximum number of clients reached.")
        used = {info.get("client_id") for info in sessions.values()}
        number = 1
        while f"client{number}" in used:
            number += 1
        client_id = f"client{number}"
        session_id = uuid.uuid4().hex
        sessions[session_id] = {
            "session_id": session_id,
            "client_id": client_id,
            "username": username,
            "status": "online",
            "pid": os.getpid(),
            "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        write_json(SESSIONS_FILE, sessions)
        return session_id, client_id
    finally:
        lock.release()


def remove_session(session_id):
    lock = ResourceLock("sessions")
    if not lock.acquire(wait=30):
        raise FSError("System is busy. Please retry later.")
    try:
        sessions = _load_sessions()
        sessions.pop(session_id, None)
        write_json(SESSIONS_FILE, sessions)
    finally:
        lock.release()


def get_session(session_id):
    if not session_id:
        raise FSError("Please login first.")
    info = _load_sessions().get(session_id)
    if not isinstance(info, dict):
        raise FSError("Not logged in. Please login first.")
    return info


def list_active_sessions():
    """Return online sessions (without session ids) sorted by client id."""
    rows = []
    for info in _live_sessions(_load_sessions()).values():
        rows.append({
            "client_id": info.get("client_id"),
            "username": info.get("username"),
            "pid": info.get("pid"),
            "login_time": info.get("login_time"),
            "status": info.get("status", "online"),
        })
    return sorted(rows, key=lambda row: str(row["client_id"]))
