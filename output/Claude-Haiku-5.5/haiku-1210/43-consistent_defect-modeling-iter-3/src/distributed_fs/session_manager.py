"""Shared session registry stored in temp/sessions.json."""

import os
from datetime import datetime

from distributed_fs.json_store import LockedJsonFile
from distributed_fs.paths import SESSIONS_FILE, TEMP_DIR


def pid_is_alive(pid):
    """Best-effort check whether a process is still running."""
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


class SessionManager:
    """Tracks online sessions shared by all client processes."""

    def __init__(self, max_clients, stale_seconds=30.0):
        self.max_clients = int(max_clients)
        self._store = LockedJsonFile(
            SESSIONS_FILE,
            os.path.join(TEMP_DIR, "sessions.lock"),
            stale_seconds=stale_seconds,
            wait_seconds=5.0,
        )

    @staticmethod
    def _prune(sessions):
        for session_id in list(sessions):
            if not pid_is_alive(sessions[session_id].get("pid")):
                del sessions[session_id]

    def register(self, session_id, client_id, username, pid):
        """Register a session. Returns False when the maximum client count is reached."""

        def mutate(data):
            sessions = data.setdefault("sessions", {})
            self._prune(sessions)
            if len(sessions) >= self.max_clients:
                return False
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": datetime.now().isoformat(timespec="seconds"),
                "pid": pid,
            }
            return True

        return self._store.update(mutate, {"sessions": {}})

    def get(self, session_id):
        """Return a copy of the session record, or None if it does not exist."""
        data = self._store.read({"sessions": {}})
        info = data.get("sessions", {}).get(session_id)
        if info is None:
            return None
        return dict(info)

    def remove(self, session_id):
        """Remove a session. Returns True if it existed."""

        def mutate(data):
            sessions = data.setdefault("sessions", {})
            return sessions.pop(session_id, None) is not None

        return self._store.update(mutate, {"sessions": {}})

    def list_active(self):
        """Return all live sessions after pruning sessions of dead processes."""

        def mutate(data):
            sessions = data.setdefault("sessions", {})
            self._prune(sessions)
            return [dict(value) for value in sessions.values()]

        return self._store.update(mutate, {"sessions": {}})
