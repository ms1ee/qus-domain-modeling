"""Shared session registry used to enforce the maximum number of clients."""

import os
import time
import uuid

from distributed_fs.config import SESSION_LOCK_FILE, SESSIONS_FILE, read_json, write_json
from distributed_fs.errors import MaxClientsError
from distributed_fs.filelock import FileLock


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
    """Stores sessions (client ID, username, status) in a shared JSON file."""

    def __init__(self, max_clients, timeout=60.0):
        self.max_clients = int(max_clients)
        self.lock = FileLock(SESSION_LOCK_FILE, timeout=timeout)

    @staticmethod
    def _load():
        return read_json(SESSIONS_FILE, {"sessions": {}}).get("sessions", {})

    @staticmethod
    def _store(sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _alive(sessions):
        return {key: value for key, value in sessions.items()
                if _pid_alive(value.get("pid"))}

    def register(self, username, client_id, pid):
        """Register a new online session. Raises MaxClientsError when full."""
        with self.lock:
            sessions = self._alive(self._load())
            if len(sessions) >= self.max_clients:
                raise MaxClientsError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": pid,
                "login_time": time.time(),
            }
            self._store(sessions)
            return session_id

    def remove(self, session_id):
        with self.lock:
            sessions = self._alive(self._load())
            sessions.pop(session_id, None)
            self._store(sessions)

    def get(self, session_id):
        return self._load().get(session_id)

    def active_sessions(self):
        return self._alive(self._load())
