"""Shared session store (temp/sessions.json), usable by multiple processes."""

import os
import time
import uuid

from . import paths
from .config import read_json, write_json
from .errors import FSError
from .locking import FileLock


def _pid_alive(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid == os.getpid():
        return True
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
    """Manages login sessions shared across client processes."""

    def __init__(self, max_clients, timeout):
        self.max_clients = int(max_clients)
        self.timeout = timeout
        self.path = paths.SESSIONS_FILE

    def _lock(self):
        return FileLock(
            "sessions",
            timeout=self.timeout,
            wait=5.0,
            busy_message="Session store is busy. Please retry later.",
        )

    def _load(self):
        data = read_json(self.path, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    def _save(self, sessions):
        write_json(self.path, {"sessions": sessions})

    @staticmethod
    def _prune(sessions):
        """Keep only online sessions whose owning process is still alive."""
        return {
            sid: info
            for sid, info in sessions.items()
            if isinstance(info, dict)
            and info.get("status") == "online"
            and _pid_alive(info.get("pid"))
        }

    def create(self, username, client_id):
        """Create a session, enforcing the maximum number of clients."""
        with self._lock():
            sessions = self._prune(self._load())
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.time(),
            }
            self._save(sessions)
        return session_id

    def get(self, session_id):
        """Return the session info for session_id or raise FSError."""
        sessions = self._prune(self._load())
        info = sessions.get(session_id) if session_id else None
        if not info:
            raise FSError("Not logged in. Please login first.")
        return dict(info)

    def remove(self, session_id):
        """Remove a session (logout)."""
        with self._lock():
            sessions = self._prune(self._load())
            sessions.pop(session_id, None)
            self._save(sessions)

    def count_active(self):
        return len(self._prune(self._load()))
