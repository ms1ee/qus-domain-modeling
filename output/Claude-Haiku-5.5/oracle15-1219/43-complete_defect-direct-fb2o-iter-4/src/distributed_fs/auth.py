"""User authentication and shared session management."""
import os
import time
import uuid

from distributed_fs.config import load_users
from distributed_fs.errors import SessionError
from distributed_fs.jsonstore import load_json, save_json
from distributed_fs.locks import FileLock
from distributed_fs.paths import SESSIONS_FILE


def authenticate(username, password):
    info = load_users().get(username)
    return info is not None and info.get("password") == password


def _pid_alive(pid):
    if not pid:
        return False
    if os.name != "posix":
        # Liveness cannot be probed safely here; assume alive.
        return True
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class SessionStore:
    """Sessions shared between client processes through temp/sessions.json."""

    LOCK_NAME = "sessions"

    def __init__(self, max_clients, timeout=30.0):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)

    def _load(self):
        data = load_json(SESSIONS_FILE, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        if not isinstance(sessions, dict):
            return {}
        return {sid: s for sid, s in sessions.items() if isinstance(s, dict)}

    @staticmethod
    def _live(sessions):
        return {sid: s for sid, s in sessions.items() if _pid_alive(s.get("pid"))}

    def _acquire(self):
        lock = FileLock(self.LOCK_NAME, self.timeout)
        if not lock.acquire(blocking_wait=5.0):
            raise SessionError("System is busy, retry later.")
        return lock

    def open(self, username, client_id):
        lock = self._acquire()
        try:
            sessions = self._live(self._load())
            if len(sessions) >= self.max_clients:
                raise SessionError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "pid": os.getpid(),
                "status": "online",
                "login_time": time.time(),
            }
            save_json(SESSIONS_FILE, {"sessions": sessions})
            return session_id
        finally:
            lock.release()

    def close(self, session_id):
        lock = self._acquire()
        try:
            sessions = self._live(self._load())
            sessions.pop(session_id, None)
            save_json(SESSIONS_FILE, {"sessions": sessions})
        finally:
            lock.release()

    def get(self, session_id):
        """Return the session record if it is online, otherwise None."""
        if not session_id:
            return None
        session = self._live(self._load()).get(session_id)
        return session

    def active(self):
        return list(self._live(self._load()).values())
