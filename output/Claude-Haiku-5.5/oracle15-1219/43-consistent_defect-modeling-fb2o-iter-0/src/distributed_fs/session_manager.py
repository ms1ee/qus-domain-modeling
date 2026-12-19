"""Shared session store (temp/sessions.json) used by all client processes."""
import os
import uuid
from datetime import datetime

from distributed_fs import paths
from distributed_fs.errors import FileSystemError
from distributed_fs.file_lock import file_lock
from distributed_fs.json_store import read_json, write_json_atomic


def _pid_alive(pid):
    """Best-effort liveness check; only performed on POSIX systems."""
    if os.name != "posix" or not isinstance(pid, int):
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
    def __init__(self, max_clients, timeout):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)

    @staticmethod
    def _load():
        data = read_json(paths.SESSIONS_FILE, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    @staticmethod
    def _save(sessions):
        write_json_atomic(paths.SESSIONS_FILE, {"sessions": sessions})

    def create_session(self, username, client_id):
        """Create an online session; enforces the maximum number of clients."""
        with file_lock("sessions", wait=10.0, timeout=self.timeout):
            sessions = {
                sid: s for sid, s in self._load().items()
                if s.get("client_id") != client_id and _pid_alive(s.get("pid"))
            }
            online = [s for s in sessions.values() if s.get("login_status") == "online"]
            if len(online) >= self.max_clients:
                raise FileSystemError("Maximum number of clients reached.")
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

    def get_session(self, session_id):
        session = self._load().get(session_id)
        if not session or session.get("login_status") != "online":
            raise FileSystemError("Not logged in or session expired. Please login first.")
        return session

    def end_session(self, session_id):
        """Remove a session. Returns the removed session or None."""
        with file_lock("sessions", wait=10.0, timeout=self.timeout):
            sessions = self._load()
            session = sessions.pop(session_id, None)
            if session is not None:
                self._save(sessions)
        return session

    def active_count(self):
        return sum(1 for s in self._load().values() if s.get("login_status") == "online")
