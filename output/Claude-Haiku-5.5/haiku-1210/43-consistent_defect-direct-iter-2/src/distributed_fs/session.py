"""Shared session registry (temp/sessions.json) enforcing the client limit."""
import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.errors import DFSError
from distributed_fs.filelock import FileLock
from distributed_fs.paths import read_json, write_json

_SESSION_LOCK = "sessions"


def _pid_alive(pid):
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
    """Tracks logged-in clients across processes using a locked JSON file."""

    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    def _lock(self):
        return FileLock(_SESSION_LOCK, wait=10.0, lock_timeout=60.0)

    def _load(self):
        data = read_json(paths.SESSIONS_FILE, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    def _save(self, sessions):
        write_json(paths.SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _alive(sessions):
        return {
            sid: info
            for sid, info in sessions.items()
            if isinstance(info, dict) and _pid_alive(info.get("pid"))
        }

    def login(self, username, client_id):
        with self._lock():
            sessions = self._alive(self._load())
            if len(sessions) >= self.max_clients:
                self._save(sessions)
                raise DFSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.time(),
            }
            self._save(sessions)
            return session_id

    def logout(self, session_id):
        with self._lock():
            sessions = self._load()
            info = sessions.pop(session_id, None)
            self._save(self._alive(sessions))
        if isinstance(info, dict):
            return info.get("username")
        return None

    def get(self, session_id):
        info = self._load().get(session_id)
        if isinstance(info, dict) and _pid_alive(info.get("pid")):
            return info
        return None

    def active_sessions(self):
        return list(self._alive(self._load()).values())
