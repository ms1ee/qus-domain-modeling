"""Shared session store (temp/sessions.json) used by all client processes."""

import os
import uuid
from datetime import datetime

from distributed_fs import settings
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.settings import atomic_write_json, read_json


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


class SessionStore:
    """Tracks online sessions; at most max_clients may be online at once."""

    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    def _lock(self):
        return FileLock("sessions", stale_after=10, wait_timeout=5)

    def _load(self):
        data = read_json(settings.SESSIONS_FILE, {})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return sessions if isinstance(sessions, dict) else {}

    def _save(self, sessions):
        atomic_write_json(settings.SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _purge(sessions):
        return {
            sid: s for sid, s in sessions.items()
            if isinstance(s, dict) and _pid_alive(s.get("pid"))
        }

    def create(self, username, client_id):
        """Create a session; raise FSError when the client limit is reached."""
        lock = self._lock()
        if not lock.acquire():
            raise FSError("System busy, please retry later.")
        try:
            sessions = self._purge(self._load())
            active = [s for s in sessions.values() if s.get("login_status") == "online"]
            if len(active) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": datetime.now().isoformat(timespec="seconds"),
                "pid": os.getpid(),
            }
            self._save(sessions)
            return session_id
        finally:
            lock.release()

    def get(self, session_id):
        """Return the session dict or None."""
        if not session_id:
            return None
        return self._load().get(session_id)

    def remove(self, session_id):
        lock = self._lock()
        if not lock.acquire():
            raise FSError("System busy, please retry later.")
        try:
            sessions = self._load()
            sessions.pop(session_id, None)
            self._save(self._purge(sessions))
        finally:
            lock.release()

    def active_count(self):
        """Number of online sessions whose client process is still alive."""
        sessions = self._purge(self._load())
        return sum(1 for s in sessions.values() if s.get("login_status") == "online")
