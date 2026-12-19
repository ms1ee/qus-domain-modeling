"""Shared session store (temp/sessions.json) with a maximum client count."""

import os
import time
import uuid

from distributed_fs.config import SESSIONS_FILE, read_json, write_json
from distributed_fs.errors import FSError
from distributed_fs.filelock import file_lock

_SESSION_BUSY = "Session store is busy. Please retry later."


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        return True  # avoid os.kill semantics on Windows; assume alive
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _prune(sessions):
    """Drop sessions whose owning process no longer exists."""
    return {sid: s for sid, s in sessions.items() if _pid_alive(s.get("pid"))}


def active_sessions():
    """Return the dictionary of live sessions (pruned and saved)."""
    with file_lock("sessions", wait=5.0, busy_message=_SESSION_BUSY):
        sessions = _prune(read_json(SESSIONS_FILE, {}))
        write_json(SESSIONS_FILE, sessions)
    return sessions


def create_session(username, client_id, max_clients):
    """Register a new session; raises FSError when the client limit is reached."""
    with file_lock("sessions", wait=5.0, busy_message=_SESSION_BUSY):
        sessions = _prune(read_json(SESSIONS_FILE, {}))
        if len(sessions) >= int(max_clients):
            raise FSError("Maximum number of clients reached.")
        session_id = uuid.uuid4().hex
        sessions[session_id] = {
            "client_id": client_id,
            "username": username,
            "status": "online",
            "pid": os.getpid(),
            "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        write_json(SESSIONS_FILE, sessions)
    return session_id


def get_session(session_id):
    """Return the session record or raise FSError if it is not valid."""
    sessions = read_json(SESSIONS_FILE, {})
    record = sessions.get(session_id)
    if not record or record.get("status") != "online":
        raise FSError("Please login first.")
    return record


def remove_session(session_id):
    """Delete a session record."""
    with file_lock("sessions", wait=5.0, busy_message=_SESSION_BUSY):
        sessions = read_json(SESSIONS_FILE, {})
        sessions.pop(session_id, None)
        write_json(SESSIONS_FILE, sessions)
