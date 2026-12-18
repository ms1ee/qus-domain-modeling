"""Shared session store (temp/sessions.json) used by all client processes."""
import os
import uuid
from datetime import datetime

from .constants import MAX_CLIENTS_MESSAGE, SESSIONS_FILE
from .errors import FSError
from .filelock import FileLock
from .jsonstore import load_json, save_json


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if pid == os.getpid() or os.name == "nt":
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
    """Tracks logged-in clients across processes."""

    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    @staticmethod
    def _load():
        data = load_json(SESSIONS_FILE, {"sessions": {}})
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
            data = {"sessions": {}}
        return data

    @staticmethod
    def _prune(data):
        data["sessions"] = {
            sid: session
            for sid, session in data["sessions"].items()
            if isinstance(session, dict) and _pid_alive(session.get("pid"))
        }

    def create(self, username, client_id, pid):
        """Create a session. Raises FSError when the client limit is reached."""
        with FileLock("sessions"):
            data = self._load()
            self._prune(data)
            if len(data["sessions"]) >= self.max_clients:
                raise FSError(MAX_CLIENTS_MESSAGE)
            session_id = uuid.uuid4().hex
            data["sessions"][session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "pid": pid,
                "login_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
            save_json(SESSIONS_FILE, data)
        return session_id

    def get(self, session_id):
        if not session_id:
            return None
        return self._load()["sessions"].get(session_id)

    def remove(self, session_id):
        with FileLock("sessions"):
            data = self._load()
            data["sessions"].pop(session_id, None)
            save_json(SESSIONS_FILE, data)

    def list_active(self):
        with FileLock("sessions"):
            data = self._load()
            self._prune(data)
            save_json(SESSIONS_FILE, data)
            return list(data["sessions"].values())
