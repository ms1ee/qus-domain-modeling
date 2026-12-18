"""Shared session store (temp/sessions.json) used by all client processes."""
import os
import time
import uuid

from .errors import FSError
from .paths import SESSIONS_FILE
from .settings import read_json, update_json


def pid_alive(pid):
    """Return True if the process with this PID still exists."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":  # pragma: no cover - Windows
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


def _live(sessions):
    return {
        sid: rec for sid, rec in sessions.items()
        if isinstance(rec, dict) and rec.get("status") == "online" and pid_alive(rec.get("pid"))
    }


class SessionManager:
    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    def create(self, username):
        """Register a new online session and return its session id."""

        def mutate(data):
            sessions = _live(data.get("sessions", {}))
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            pid = os.getpid()
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": f"client_{pid}",
                "username": username,
                "status": "online",
                "pid": pid,
                "login_time": time.time(),
            }
            data["sessions"] = sessions
            return session_id

        return update_json(SESSIONS_FILE, "sessions", mutate, {"sessions": {}})

    def get(self, session_id):
        """Return the session record if it is valid, otherwise None."""
        if not session_id:
            return None
        data = read_json(SESSIONS_FILE, {"sessions": {}})
        rec = data.get("sessions", {}).get(session_id)
        if not isinstance(rec, dict):
            return None
        if rec.get("status") != "online" or not pid_alive(rec.get("pid")):
            return None
        return rec

    def remove(self, session_id):
        def mutate(data):
            data.setdefault("sessions", {}).pop(session_id, None)

        update_json(SESSIONS_FILE, "sessions", mutate, {"sessions": {}})

    def active(self):
        """Return the list of live session records."""
        data = read_json(SESSIONS_FILE, {"sessions": {}})
        return list(_live(data.get("sessions", {})).values())
