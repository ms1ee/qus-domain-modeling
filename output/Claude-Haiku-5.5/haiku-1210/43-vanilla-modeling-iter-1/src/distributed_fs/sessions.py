"""Shared session store (temp/sessions.json) used for login state."""

import os
import uuid
from datetime import datetime

from distributed_fs.errors import FileSystemError
from distributed_fs.locks import FileLock
from distributed_fs.settings import (
    OPERATION_TIMEOUT,
    SESSIONS_FILE,
    read_json,
    write_json_atomic,
)


def _pid_alive(pid):
    """Best-effort check whether a process is still running."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        # Signal 0 is not a safe liveness probe on Windows; keep the session.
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
    """Stores online sessions in a shared JSON file."""

    def __init__(self, max_clients, timeout=OPERATION_TIMEOUT):
        self.max_clients = int(max_clients)
        self.timeout = timeout

    @staticmethod
    def _load():
        data = read_json(SESSIONS_FILE, [])
        return data if isinstance(data, list) else []

    @staticmethod
    def _save(sessions):
        write_json_atomic(SESSIONS_FILE, sessions)

    def _alive(self):
        return [s for s in self._load() if _pid_alive(s.get("pid"))]

    def register(self, username, client_id, pid):
        """Create a session. Returns (session_id, None) or (None, error_message)."""
        lock = FileLock("sessions", self.timeout)
        if not lock.acquire():
            return None, "Session store is busy. Please retry later."
        try:
            sessions = self._alive()
            if len(sessions) >= self.max_clients:
                self._save(sessions)
                return None, "Maximum number of clients reached."
            session_id = uuid.uuid4().hex
            sessions.append({
                "session_id": session_id,
                "username": username,
                "client_id": client_id,
                "pid": pid,
                "login_status": "online",
                "login_time": datetime.now().isoformat(timespec="seconds"),
            })
            self._save(sessions)
            return session_id, None
        finally:
            lock.release()

    def get(self, session_id):
        """Return the online session dictionary or None."""
        if not session_id:
            return None
        for session in self._alive():
            if session.get("session_id") == session_id:
                return session
        return None

    def remove(self, session_id):
        """Remove a session (logout)."""
        lock = FileLock("sessions", self.timeout)
        if not lock.acquire():
            raise FileSystemError("Session store is busy. Please retry later.")
        try:
            sessions = [s for s in self._alive() if s.get("session_id") != session_id]
            self._save(sessions)
        finally:
            lock.release()

    def active(self):
        """Return all online sessions."""
        return self._alive()
