"""Shared session table stored in temp/sessions.json.

Each session belongs to one client process. Sessions whose owning
process no longer exists are pruned automatically.
"""
import os
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json, update_json
from distributed_fs.paths import SESSIONS_FILE

LOCK_NAME = "sessions"
DEFAULT_TABLE = {"sessions": {}}


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _pid_alive(pid):
    if os.name != "posix":
        return True
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (OSError, TypeError, ValueError):
        return False
    return True


def _online(session):
    return (isinstance(session, dict)
            and session.get("login_status") == "online"
            and _pid_alive(session.get("pid")))


def _prune(sessions):
    for sid in [k for k, v in sessions.items() if not _online(v)]:
        del sessions[sid]


def create_session(client_id, username, max_clients):
    """Create a session for a client. Enforces the maximum number of clients."""
    pid = os.getpid()

    def updater(data):
        sessions = data.setdefault("sessions", {})
        _prune(sessions)
        if any(v.get("client_id") == client_id for v in sessions.values()):
            raise FSError("This client is already logged in.")
        if len(sessions) >= int(max_clients):
            raise FSError("Maximum number of clients reached.")
        sid = uuid.uuid4().hex
        sessions[sid] = {
            "session_id": sid,
            "client_id": client_id,
            "username": username,
            "pid": pid,
            "login_status": "online",
            "created_at": _now(),
        }
        return sid

    return update_json(SESSIONS_FILE, LOCK_NAME, DEFAULT_TABLE, updater)


def get_session(session_id):
    """Return a copy of the session dict if it is online, else None."""
    if not session_id:
        return None
    data = read_json(SESSIONS_FILE, DEFAULT_TABLE)
    sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
    session = sessions.get(session_id)
    if session is None or not _online(session):
        return None
    return dict(session)


def end_session(session_id):
    """Remove a session. Returns True if it existed."""
    def updater(data):
        return data.setdefault("sessions", {}).pop(session_id, None) is not None

    return update_json(SESSIONS_FILE, LOCK_NAME, DEFAULT_TABLE, updater)


def list_sessions():
    """Return all online sessions sorted by creation time."""
    data = read_json(SESSIONS_FILE, DEFAULT_TABLE)
    sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
    active = [dict(v) for v in sessions.values() if _online(v)]
    return sorted(active, key=lambda s: str(s.get("created_at", "")))
