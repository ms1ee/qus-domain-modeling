"""Shared session store (temp/sessions.json) enforcing the client limit."""

import os
import time
import uuid

from distributed_fs.errors import FileBusyError
from distributed_fs.fsutils import load_json, save_json
from distributed_fs.locks import file_lock
from distributed_fs.paths import SESSIONS_FILE

SESSION_LOCK = "sessions"


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name != "posix":
        return True  # liveness check not performed on non-POSIX systems
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class SessionManager:
    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    def _load(self):
        data = load_json(SESSIONS_FILE, {"sessions": {}})
        raw = data.get("sessions", {}) if isinstance(data, dict) else {}
        if not isinstance(raw, dict):
            raw = {}
        # Drop sessions whose owning process no longer exists.
        return {
            sid: s for sid, s in raw.items()
            if isinstance(s, dict) and _pid_alive(s.get("pid"))
        }

    def open_session(self, username, client_id):
        """Create a session. Returns (session_id, message); session_id None on failure."""
        with file_lock(SESSION_LOCK, timeout=5.0,
                       busy_message="Session store is busy, please retry later."):
            sessions = self._load()
            if len(sessions) >= self.max_clients:
                return None, "Maximum number of clients reached."
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.time(),
            }
            save_json(SESSIONS_FILE, {"sessions": sessions})
        return session_id, "Login successful."

    def close_session(self, session_id):
        with file_lock(SESSION_LOCK, timeout=5.0,
                       busy_message="Session store is busy, please retry later."):
            sessions = self._load()
            sessions.pop(session_id, None)
            save_json(SESSIONS_FILE, {"sessions": sessions})

    def get(self, session_id):
        return self._load().get(session_id)

    def list_sessions(self):
        return list(self._load().values())

    def active_count(self):
        return len(self._load())
