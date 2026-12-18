"""Shared session file (temp/sessions.json) used by all client processes."""
import os
import uuid

from distributed_fs import paths, settings
from distributed_fs.errors import FSError
from distributed_fs.file_lock import run_locked

LOCK_NAME = "sessions"
BUSY_MESSAGE = "System is busy, please retry later."


def _pid_alive(pid):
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


class SessionStore:
    def __init__(self, timeout):
        self.timeout = timeout

    def _load(self):
        data = settings.read_json(paths.SESSIONS_FILE, {"sessions": []})
        sessions = data.get("sessions", []) if isinstance(data, dict) else []
        if not isinstance(sessions, list):
            return []
        return [s for s in sessions if isinstance(s, dict)]

    def _save(self, sessions):
        settings.write_json_atomic(paths.SESSIONS_FILE, {"sessions": sessions})

    def list_sessions(self):
        """Return online sessions of live client processes."""
        return [
            s for s in self._load()
            if s.get("loginStatus") == "online" and _pid_alive(s.get("pid"))
        ]

    def get(self, session_id):
        for session in self.list_sessions():
            if session.get("sessionId") == session_id:
                return session
        return None

    def register(self, session_id, client_id, username, max_clients):
        """Register a logged-in client; enforce the maximum number of clients."""
        def operation():
            sessions = [s for s in self._load() if _pid_alive(s.get("pid"))]
            others = [s for s in sessions if s.get("clientId") != client_id]
            if len(others) >= max_clients:
                raise FSError("Maximum number of clients reached.")
            others.append({
                "sessionId": session_id,
                "clientId": client_id,
                "username": username,
                "loginStatus": "online",
                "loginTime": settings.now_iso(),
                "pid": os.getpid(),
            })
            self._save(others)

        run_locked(LOCK_NAME, self.timeout, operation, BUSY_MESSAGE, wait=self.timeout)

    def remove(self, session_id):
        """Remove a session (logout)."""
        def operation():
            sessions = self._load()
            self._save([s for s in sessions if s.get("sessionId") != session_id])

        run_locked(LOCK_NAME, self.timeout, operation, BUSY_MESSAGE, wait=self.timeout)

    @staticmethod
    def new_session_id():
        return uuid.uuid4().hex
