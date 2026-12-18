"""Shared session management stored in temp/sessions.json."""
import os
import time
import uuid

from distributed_fs.config import SESSIONS_FILE, read_json, write_json_atomic
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock

MAX_CLIENTS_MESSAGE = "Maximum number of clients reached."


def _pid_alive(pid):
    """Best-effort check whether a process is still running."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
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
    """Keeps the list of online sessions shared by all client processes."""

    def __init__(self, max_clients=3, timeout=30.0):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)

    def _mutate(self, fn):
        lock = FileLock("sessions", timeout=self.timeout, wait=5.0)
        if not lock.acquire():
            raise FSError("Session store is busy. Please retry later.")
        try:
            data = read_json(SESSIONS_FILE, {"sessions": []})
            raw = data.get("sessions", []) if isinstance(data, dict) else []
            sessions = [s for s in raw if isinstance(s, dict) and _pid_alive(s.get("pid"))]
            result = fn(sessions)
            write_json_atomic(SESSIONS_FILE, {"sessions": sessions})
            return result
        finally:
            lock.release()

    def create(self, username):
        """Register a new online session. Raises FSError when capacity is reached."""
        pid = os.getpid()

        def add(sessions):
            if len(sessions) >= self.max_clients:
                raise FSError(MAX_CLIENTS_MESSAGE)
            session = {
                "session_id": uuid.uuid4().hex,
                "client_id": f"client_{pid}",
                "username": username,
                "pid": pid,
                "status": "online",
                "login_time": time.time(),
            }
            sessions.append(session)
            return dict(session)

        return self._mutate(add)

    def active(self):
        """Return a list copy of all active sessions."""
        return self._mutate(lambda sessions: [dict(s) for s in sessions])

    def get(self, session_id):
        for session in self.active():
            if session["session_id"] == session_id:
                return session
        return None

    def remove(self, session_id):
        def drop(sessions):
            sessions[:] = [s for s in sessions if s["session_id"] != session_id]

        self._mutate(drop)
