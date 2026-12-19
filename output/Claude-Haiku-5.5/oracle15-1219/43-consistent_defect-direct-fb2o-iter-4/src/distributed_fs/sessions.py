"""Shared session store (temp/sessions.json) for up to N concurrent clients."""
import os
import time
import uuid

from distributed_fs import config
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock

SESSION_RESOURCE = "sessions"


def pid_alive(pid):
    """Return True if the process is alive (always True on Windows)."""
    if os.name == "nt":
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


class SessionManager:
    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    @staticmethod
    def _load():
        data = config.load_json(config.SESSIONS_FILE, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    @staticmethod
    def _save(sessions):
        config.save_json(config.SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _is_live(session):
        return session.get("status") == "online" and pid_alive(session.get("client_id"))

    @staticmethod
    def _lock():
        return FileLock(SESSION_RESOURCE, "sessions", wait=5,
                        busy_message="Session store is busy, please retry later.")

    def login(self, username, client_id):
        with self._lock():
            sessions = {sid: s for sid, s in self._load().items() if self._is_live(s)}
            if any(s.get("client_id") == client_id for s in sessions.values()):
                self._save(sessions)
                raise FSError("This client already has an active session.")
            if len(sessions) >= self.max_clients:
                self._save(sessions)
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            self._save(sessions)
            return session_id

    def get(self, session_id):
        session = self._load().get(session_id)
        if session and self._is_live(session):
            return dict(session)
        return None

    def logout(self, session_id):
        with self._lock():
            sessions = self._load()
            session = sessions.pop(session_id, None)
            self._save(sessions)
            return session

    def active_sessions(self):
        return [s for s in self._load().values() if self._is_live(s)]

    def count_active(self):
        return len(self.active_sessions())
