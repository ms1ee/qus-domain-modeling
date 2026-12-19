"""User authentication and shared session management (temp/sessions.json)."""
import hmac
import os
import uuid

from distributed_fs.config import SESSIONS_FILE, load_users
from distributed_fs.filelock import locked
from distributed_fs.utils import now_str, read_json, write_json

BUSY_MESSAGE = "System is busy, please retry later."
SESSION_LOCK = "sessions"


def pid_alive(pid):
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


class UserStore:
    """Authenticates users against config/users.json."""

    def __init__(self):
        self._users = load_users()

    def authenticate(self, username, password):
        expected = self._users.get(username)
        if expected is None:
            return False
        return hmac.compare_digest(expected.encode("utf-8"), str(password).encode("utf-8"))


class SessionStore:
    """Session records shared by all client processes through a JSON file."""

    def __init__(self, max_clients, stale_after, wait_seconds=5):
        self.max_clients = max_clients
        self.stale_after = stale_after
        self.wait_seconds = wait_seconds

    def _locked(self):
        return locked(SESSION_LOCK, self.stale_after, self.wait_seconds, BUSY_MESSAGE)

    @staticmethod
    def _load_live():
        sessions = read_json(SESSIONS_FILE, {})
        if not isinstance(sessions, dict):
            return {}
        return {sid: rec for sid, rec in sessions.items()
                if isinstance(rec, dict) and pid_alive(rec.get("pid"))}

    def active(self):
        with self._locked():
            live = self._load_live()
            write_json(SESSIONS_FILE, live)
            return live

    def create(self, username, client_id, pid):
        """Create a session; return the session id, or None when the client limit is reached."""
        with self._locked():
            live = self._load_live()
            if len(live) >= self.max_clients:
                write_json(SESSIONS_FILE, live)
                return None
            session_id = uuid.uuid4().hex
            live[session_id] = {
                "session_id": session_id,
                "username": username,
                "client_id": client_id,
                "pid": pid,
                "login_status": "online",
                "login_time": now_str(),
            }
            write_json(SESSIONS_FILE, live)
            return session_id

    def get(self, session_id):
        sessions = read_json(SESSIONS_FILE, {})
        if not isinstance(sessions, dict):
            return None
        record = sessions.get(session_id)
        return record if isinstance(record, dict) else None

    def remove(self, session_id):
        with self._locked():
            live = self._load_live()
            record = live.pop(session_id, None)
            write_json(SESSIONS_FILE, live)
            return record
