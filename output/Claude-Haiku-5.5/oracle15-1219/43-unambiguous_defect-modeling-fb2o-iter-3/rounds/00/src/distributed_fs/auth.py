"""User authentication and shared session management (temp/sessions.json)."""

import hmac
import os
import uuid

from distributed_fs.common import (
    DEFAULT_USERS, SESSIONS_FILE, USERS_FILE, FSError, now_iso, read_json, write_json,
)
from distributed_fs.locking import ResourceLock

SESSION_LOCK_TIMEOUT = 30


def load_users():
    users = read_json(USERS_FILE, DEFAULT_USERS)
    return users if isinstance(users, dict) else dict(DEFAULT_USERS)


def authenticate(username, password):
    expected = load_users().get(username)
    if not isinstance(expected, str) or not isinstance(password, str):
        return False
    return hmac.compare_digest(expected.encode("utf-8"), password.encode("utf-8"))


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
    data = read_json(SESSIONS_FILE, {"sessions": {}})
    if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
        return {"sessions": {}}
    return data


def _live_sessions(data):
    return {
        sid: session
        for sid, session in data["sessions"].items()
        if isinstance(session, dict)
        and session.get("login_status") == "online"
        and pid_alive(session.get("pid"))
    }


def _acquire_session_lock(owner):
    lock = ResourceLock("sessions", owner=owner, timeout=SESSION_LOCK_TIMEOUT)
    if not lock.acquire(wait=10):
        raise FSError("System busy, please retry later.")
    return lock


def active_sessions():
    """Return the list of online sessions whose client process is alive."""
    return list(_live_sessions(_load_sessions()).values())


def register_session(username, client_id, max_clients):
    """Create a session for username; enforce the maximum number of clients."""
    lock = _acquire_session_lock(client_id)
    try:
        live = _live_sessions(_load_sessions())
        if len(live) >= max_clients:
            raise FSError("Maximum number of clients reached.")
        session = {
            "session_id": uuid.uuid4().hex,
            "client_id": client_id,
            "username": username,
            "pid": os.getpid(),
            "login_status": "online",
            "login_time": now_iso(),
        }
        live[session["session_id"]] = session
        write_json(SESSIONS_FILE, {"sessions": live})
        return dict(session)
    finally:
        lock.release()


def get_session(session_id):
    if not session_id:
        return None
    session = _load_sessions()["sessions"].get(session_id)
    if isinstance(session, dict) and session.get("login_status") == "online":
        return session
    return None


def remove_session(session_id):
    lock = _acquire_session_lock(session_id)
    try:
        data = _load_sessions()
        data["sessions"].pop(session_id, None)
        write_json(SESSIONS_FILE, data)
    finally:
        lock.release()
