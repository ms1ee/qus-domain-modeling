"""Shared session store (temp/sessions.json) used to track logged-in clients."""
import os
import time

from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import SESSIONS_FILE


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


class SessionStore:
    """Session records shared by all client processes."""

    LOCK_RESOURCE = "sessions"

    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    def _lock(self):
        return FileLock(self.LOCK_RESOURCE, str(os.getpid()), timeout=30, wait=5)

    @staticmethod
    def _load():
        data = read_json(SESSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _live(sessions):
        return {sid: info for sid, info in sessions.items()
                if isinstance(info, dict) and _pid_alive(info.get("pid"))}

    def create(self, username, client_id, pid):
        """Create an online session. Raises FSError when the client limit is reached."""
        lock = self._lock()
        if not lock.acquire():
            raise FSError("Session store is busy, please retry later.", 503)
        try:
            sessions = self._live(self._load())
            online = [s for s in sessions.values() if s.get("login_status") == "online"]
            if len(online) >= self.max_clients:
                raise FSError("Maximum number of clients reached.", 429)
            session_id = f"sess_{client_id}_{time.time_ns()}"
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "pid": pid,
            }
            write_json(SESSIONS_FILE, sessions)
            return session_id
        finally:
            lock.release()

    def get(self, session_id):
        """Return the live session record, or None."""
        if not session_id:
            return None
        info = self._load().get(session_id)
        if not isinstance(info, dict) or not _pid_alive(info.get("pid")):
            return None
        return info

    def remove(self, session_id):
        """Delete a session record."""
        lock = self._lock()
        if not lock.acquire():
            raise FSError("Session store is busy, please retry later.", 503)
        try:
            sessions = self._load()
            sessions.pop(session_id, None)
            write_json(SESSIONS_FILE, sessions)
        finally:
            lock.release()

    def list_active(self):
        """Return online sessions of live client processes, sorted by client ID."""
        sessions = self._live(self._load())
        active = [s for s in sessions.values() if s.get("login_status") == "online"]
        return sorted(active, key=lambda s: str(s.get("client_id")))
