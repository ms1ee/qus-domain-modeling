"""User authentication and the shared session store (temp/sessions.json)."""

import hmac
import os
import uuid
from datetime import datetime

from distributed_fs.config import SESSIONS_FILE, load_users
from distributed_fs.errors import FSError
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.locking import FileLock


def _pid_alive(pid):
    """Best-effort check whether a process is still running."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


class UserStore:
    """Authenticates users against config/users.json."""

    def authenticate(self, username, password):
        if not isinstance(username, str) or not isinstance(password, str):
            return False
        users = load_users()
        stored = users.get(username)
        if stored is None:
            return False
        return hmac.compare_digest(stored.encode("utf-8"), password.encode("utf-8"))


class SessionStore:
    """Shared session information across client processes."""

    LOCK_WAIT = 5.0

    def __init__(self, max_clients, timeout=60):
        self.max_clients = int(max_clients)
        self.timeout = timeout

    def _read(self):
        data = read_json(SESSIONS_FILE, {"sessions": {}})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    def _write(self, sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _prune(sessions):
        return {sid: s for sid, s in sessions.items() if _pid_alive(s.get("pid"))}

    def login(self, username, client_id):
        """Create a session. Raises FSError when the maximum number of clients is reached."""
        lock = FileLock("sessions", self.timeout)
        if not lock.acquire(wait=self.LOCK_WAIT):
            raise FSError("System is busy, please retry later.")
        try:
            sessions = self._prune(self._read())
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            session = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": datetime.now().isoformat(timespec="seconds"),
                "pid": os.getpid(),
            }
            sessions[session_id] = session
            self._write(sessions)
            return dict(session)
        finally:
            lock.release()

    def logout(self, session_id):
        """Remove a session. Returns the removed session or None."""
        lock = FileLock("sessions", self.timeout)
        if not lock.acquire(wait=self.LOCK_WAIT):
            raise FSError("System is busy, please retry later.")
        try:
            sessions = self._prune(self._read())
            session = sessions.pop(session_id, None)
            self._write(sessions)
            if session is not None:
                session = dict(session)
                session["login_status"] = "offline"
            return session
        finally:
            lock.release()

    def get(self, session_id):
        session = self._read().get(session_id)
        if session is None or not _pid_alive(session.get("pid")):
            return None
        return dict(session)

    def count(self):
        return len(self._prune(self._read()))
