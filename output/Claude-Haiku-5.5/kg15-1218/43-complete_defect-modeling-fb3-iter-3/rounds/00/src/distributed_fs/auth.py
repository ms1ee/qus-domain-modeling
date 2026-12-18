"""User authentication and session management (shared JSON session file)."""

import os
import time
import uuid

from distributed_fs.config import load_users
from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.locking import ResourceLock
from distributed_fs.paths import SESSIONS_FILE

SESSION_BUSY = "Session store is busy. Please retry later."


def make_client_id():
    """Client identifier for this process."""
    return "client_%d" % os.getpid()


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


class Authenticator:
    """Checks usernames and passwords against config/users.json."""

    def authenticate(self, username, password):
        record = load_users().get(username)
        if not isinstance(record, dict):
            raise FSError("Login failed: unknown user '%s'." % username)
        if record.get("password") != password:
            raise FSError("Login failed: incorrect password.")
        return True


class SessionManager:
    """Stores session information in a shared JSON file under temp/."""

    def __init__(self, max_clients, timeout_seconds=30):
        self.max_clients = int(max_clients)
        self.timeout_seconds = timeout_seconds

    def _load(self):
        data = read_json(SESSIONS_FILE, {"sessions": []})
        sessions = data.get("sessions", []) if isinstance(data, dict) else []
        return [s for s in sessions if isinstance(s, dict)]

    def _save(self, sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _live(sessions):
        return [s for s in sessions
                if s.get("login_status") == "online" and _pid_alive(s.get("pid"))]

    def create_session(self, username, client_id):
        with ResourceLock("sessions", self.timeout_seconds, 5.0, SESSION_BUSY):
            sessions = self._live(self._load())
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session = {
                "session_id": uuid.uuid4().hex,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "pid": os.getpid(),
            }
            sessions.append(session)
            self._save(sessions)
        return session

    def get_session(self, session_id):
        for session in self._live(self._load()):
            if session.get("session_id") == session_id:
                return session
        return None

    def remove_session(self, session_id):
        with ResourceLock("sessions", self.timeout_seconds, 5.0, SESSION_BUSY):
            sessions = [s for s in self._load() if s.get("session_id") != session_id]
            self._save(self._live(sessions))

    def list_online(self):
        return self._live(self._load())
