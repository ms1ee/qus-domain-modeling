"""Shared session management stored in temp/sessions.json."""
import os
import time
import uuid

from distributed_fs.config import read_json, write_json
from distributed_fs.errors import DFSError
from distributed_fs.filelock import FileLock
from distributed_fs.paths import SESSIONS_FILE


def _pid_alive(pid):
    """Best-effort check whether a process is still running."""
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


class SessionManager:
    """Tracks which clients are logged in, enforcing the maximum client count."""

    def __init__(self, max_clients, timeout=30.0):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)

    def _load(self):
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return sessions if isinstance(sessions, dict) else {}

    def _save(self, sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _prune(sessions):
        for record in sessions.values():
            if record.get("status") == "online" and not _pid_alive(record.get("pid")):
                record["status"] = "offline"
        return {key: value for key, value in sessions.items()
                if value.get("status") == "online"}

    def login(self, username, client_id):
        """Create a new online session and return its session id."""
        with FileLock("sessions", self.timeout):
            sessions = self._prune(self._load())
            if len(sessions) >= self.max_clients:
                self._save(sessions)
                raise DFSError("Maximum number of clients reached.")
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
        """Return a copy of an online session record, or None."""
        if not session_id:
            return None
        record = self._load().get(session_id)
        if record and record.get("status") == "online" and _pid_alive(record.get("pid")):
            return dict(record)
        return None

    def logout(self, session_id):
        """Mark a session as offline."""
        with FileLock("sessions", self.timeout):
            sessions = self._load()
            if session_id in sessions:
                sessions[session_id]["status"] = "offline"
            self._save(self._prune(sessions))

    def active(self):
        """Return the list of online sessions."""
        sessions = self._prune(self._load())
        return [dict(record) for record in sessions.values()]
