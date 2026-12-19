"""Session management shared between processes through a JSON file."""

import datetime
import os
import uuid

from distributed_fs.config import SESSIONS_FILE, load_users, read_json, write_json
from distributed_fs.errors import FSError
from distributed_fs.filelock import locked

SESSIONS_RESOURCE = "sessions"


def _pid_alive(pid):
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
    """Tracks logged-in clients in temp/sessions.json."""

    def __init__(self, max_clients, timeout):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)

    def authenticate(self, username, password):
        """Check credentials against config/users.json."""
        users = load_users()
        return username in users and users[username] == password

    @staticmethod
    def _load():
        data = read_json(SESSIONS_FILE, {"sessions": {}})
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
            return {"sessions": {}}
        return data

    @staticmethod
    def _alive_sessions(sessions):
        alive = {}
        for session_id, record in sessions.items():
            if not isinstance(record, dict):
                continue
            pid = record.get("pid")
            if os.name == "nt" or not isinstance(pid, int) or _pid_alive(pid):
                alive[session_id] = record
        return alive

    def create_session(self, username, client_id):
        """Create a session for ``username``; raises FSError when full."""
        with locked(SESSIONS_RESOURCE, self.timeout, wait=self.timeout):
            data = self._load()
            sessions = self._alive_sessions(data["sessions"])
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": datetime.datetime.now().isoformat(timespec="seconds"),
                "pid": os.getpid(),
            }
            write_json(SESSIONS_FILE, {"sessions": sessions})
            return session_id

    def get_session(self, session_id):
        """Return a copy of the session record or None."""
        data = self._load()
        sessions = self._alive_sessions(data["sessions"])
        record = sessions.get(session_id)
        return dict(record) if record else None

    def remove_session(self, session_id):
        """Remove a session. Returns True if it existed."""
        with locked(SESSIONS_RESOURCE, self.timeout, wait=self.timeout):
            data = self._load()
            sessions = self._alive_sessions(data["sessions"])
            removed = sessions.pop(session_id, None) is not None
            write_json(SESSIONS_FILE, {"sessions": sessions})
            return removed

    def active_sessions(self):
        """Return the list of currently active session records."""
        data = self._load()
        return list(self._alive_sessions(data["sessions"]).values())
