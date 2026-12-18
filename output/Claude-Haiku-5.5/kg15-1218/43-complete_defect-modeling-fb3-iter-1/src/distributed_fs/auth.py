"""User authentication (config/users.json) and shared session store (temp/sessions.json)."""

import contextlib
import os
import secrets
import uuid

from distributed_fs.errors import FSError
from distributed_fs.locking import ResourceLock
from distributed_fs.paths import DEFAULT_USERS, SESSIONS_FILE, USERS_FILE
from distributed_fs.util import now_str, read_json, write_json_atomic


class UserStore:
    def __init__(self):
        if not os.path.isfile(USERS_FILE):
            write_json_atomic(USERS_FILE, {"users": dict(DEFAULT_USERS)})

    def verify(self, username, password):
        data = read_json(USERS_FILE, {"users": {}})
        users = data.get("users", {}) if isinstance(data, dict) else {}
        if not isinstance(users, dict) or not isinstance(username, str) or not isinstance(password, str):
            return False
        stored = users.get(username)
        if stored is None:
            return False
        return secrets.compare_digest(str(stored), password)


class SessionStore:
    LOCK_NAME = "sessions"

    def __init__(self, timeout):
        self.timeout = timeout

    def _read(self):
        data = read_json(SESSIONS_FILE, {"sessions": []})
        sessions = data.get("sessions", []) if isinstance(data, dict) else []
        if not isinstance(sessions, list):
            return []
        return [item for item in sessions if isinstance(item, dict)]

    def _write(self, sessions):
        write_json_atomic(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _prune(sessions):
        """Drop sessions whose owning process no longer exists (POSIX only)."""
        if os.name == "nt":
            return sessions
        alive = []
        for session in sessions:
            pid = session.get("pid")
            if not isinstance(pid, int):
                continue
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                continue
            except PermissionError:
                pass
            except OSError:
                pass
            alive.append(session)
        return alive

    @contextlib.contextmanager
    def _locked(self):
        lock = ResourceLock(self.LOCK_NAME, self.timeout)
        if not lock.acquire_blocking():
            raise FSError("Session store is busy, please retry later.")
        try:
            yield
        finally:
            lock.release()

    def open(self, username, client_id, max_clients):
        with self._locked():
            sessions = self._prune(self._read())
            if len(sessions) >= max_clients:
                self._write(sessions)
                raise FSError("Maximum number of clients reached.")
            session = {
                "session_id": uuid.uuid4().hex,
                "client_id": client_id,
                "pid": os.getpid(),
                "username": username,
                "login_status": "online",
                "login_time": now_str(),
            }
            sessions.append(session)
            self._write(sessions)
            return session

    def close(self, session_id):
        with self._locked():
            sessions = self._prune(self._read())
            found = None
            remaining = []
            for session in sessions:
                if found is None and session.get("session_id") == session_id:
                    found = session
                else:
                    remaining.append(session)
            self._write(remaining)
            return found

    def find(self, session_id):
        if not session_id:
            return None
        for session in self._prune(self._read()):
            if session.get("session_id") == session_id:
                return session
        return None

    def active(self):
        return self._prune(self._read())
