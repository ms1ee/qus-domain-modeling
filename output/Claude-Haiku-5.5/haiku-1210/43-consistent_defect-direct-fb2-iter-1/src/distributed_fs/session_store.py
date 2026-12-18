"""Shared session registry stored in temp/sessions.json (limits active clients)."""

import os
import time
import uuid

from distributed_fs import config
from distributed_fs.config import load_json, save_json
from distributed_fs.locking import file_lock

LOCK_NAME = "sessions"
LOCK_TIMEOUT = 5.0


def is_pid_alive(pid):
    """Return True if the process with pid appears to be running."""
    if not pid:
        return False
    if os.name == "nt":
        # os.kill on Windows is not a safe probe; assume alive.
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


def _load_live():
    data = load_json(config.SESSIONS_FILE, {"sessions": {}})
    sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
    if not isinstance(sessions, dict):
        return {}
    return {sid: s for sid, s in sessions.items()
            if isinstance(s, dict) and is_pid_alive(s.get("pid"))}


def _save(sessions):
    save_json(config.SESSIONS_FILE, {"sessions": sessions})


def add_session(username, client_id, max_clients):
    """Register a new online session; return session id or None when full."""
    with file_lock(LOCK_NAME, exclusive=True, timeout=LOCK_TIMEOUT):
        sessions = _load_live()
        if len(sessions) >= max_clients:
            return None
        session_id = uuid.uuid4().hex
        sessions[session_id] = {
            "session_id": session_id,
            "client_id": client_id,
            "username": username,
            "pid": os.getpid(),
            "status": "online",
            "login_time": time.time(),
        }
        _save(sessions)
        return session_id


def get_session(session_id):
    """Return the session record for session_id, or None."""
    if not session_id:
        return None
    with file_lock(LOCK_NAME, exclusive=False, timeout=LOCK_TIMEOUT):
        return _load_live().get(session_id)


def remove_session(session_id):
    """Remove a session from the registry."""
    with file_lock(LOCK_NAME, exclusive=True, timeout=LOCK_TIMEOUT):
        sessions = _load_live()
        if session_id in sessions:
            del sessions[session_id]
            _save(sessions)


def active_sessions():
    """Return a list of active session records."""
    with file_lock(LOCK_NAME, exclusive=False, timeout=LOCK_TIMEOUT):
        return list(_load_live().values())


def count_active():
    """Return the number of active sessions."""
    return len(active_sessions())
