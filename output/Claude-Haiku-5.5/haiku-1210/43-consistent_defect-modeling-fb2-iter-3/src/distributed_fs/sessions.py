"""Shared session store (temp/sessions.json) used by all client processes."""
import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.errors import FSError
from distributed_fs.fileutil import read_json, write_json
from distributed_fs.protocol import STATUS_BUSY

SESSION_LOCK = "sessions"
SESSION_LOCK_WAIT = 5.0


class SessionStore:
    def __init__(self, locks, max_clients, path=paths.SESSIONS_FILE):
        self.locks = locks
        self.max_clients = int(max_clients)
        self.path = path

    def _load(self):
        data = read_json(self.path, {})
        if isinstance(data, dict) and isinstance(data.get("sessions"), dict):
            return data["sessions"]
        return {}

    def _save(self, sessions):
        write_json(self.path, {"sessions": sessions})

    @staticmethod
    def _pid_alive(pid):
        if not isinstance(pid, int) or pid <= 0:
            return False
        if os.name != "posix":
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

    def _prune(self, sessions):
        return {sid: s for sid, s in sessions.items()
                if isinstance(s, dict) and self._pid_alive(s.get("pid"))}

    def create(self, username):
        """Create a session; returns the session id, or None if the limit is reached."""
        with self.locks.hold(SESSION_LOCK, wait=SESSION_LOCK_WAIT) as acquired:
            if not acquired:
                raise FSError("Session store is busy. Please retry later.", STATUS_BUSY)
            sessions = self._prune(self._load())
            if len(sessions) >= self.max_clients:
                self._save(sessions)
                return None
            pid = os.getpid()
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "username": username,
                "client_id": f"client{pid}",
                "pid": pid,
                "login_status": "online",
                "login_time": time.time(),
            }
            self._save(sessions)
            return session_id

    def get(self, session_id):
        if not session_id:
            return None
        session = self._load().get(session_id)
        return session if isinstance(session, dict) else None

    def remove(self, session_id):
        with self.locks.hold(SESSION_LOCK, wait=SESSION_LOCK_WAIT) as acquired:
            if not acquired:
                raise FSError("Session store is busy. Please retry later.", STATUS_BUSY)
            sessions = self._prune(self._load())
            sessions.pop(session_id, None)
            self._save(sessions)

    def active_count(self):
        return len(self._prune(self._load()))
