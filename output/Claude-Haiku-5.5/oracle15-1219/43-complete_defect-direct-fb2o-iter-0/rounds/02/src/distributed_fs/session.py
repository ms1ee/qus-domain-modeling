"""Shared session management stored in temp/sessions.json."""
import os
import time
import uuid

from distributed_fs.config import SESSIONS_FILE
from distributed_fs.utils import FileSystemError, read_json, update_json


def _pid_from_client_id(client_id):
    try:
        return int(str(client_id).rsplit("_", 1)[1])
    except (IndexError, ValueError):
        return None


def _process_alive(pid):
    if os.name != "posix":
        return True  # cannot probe reliably; assume alive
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
    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    def _sessions(self):
        data = read_json(SESSIONS_FILE, {"sessions": {}})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    def create(self, client_id, username):
        """Create an online session; raises when the client limit is reached."""
        max_clients = self.max_clients

        def updater(data):
            sessions = data.setdefault("sessions", {})
            # Drop sessions left behind by client processes that no longer exist.
            for sid in list(sessions):
                pid = _pid_from_client_id(sessions[sid].get("client_id"))
                if pid is not None and not _process_alive(pid):
                    del sessions[sid]
            if len(sessions) >= max_clients:
                raise FileSystemError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "status": "online",
                "login_time": time.time(),
            }
            return session_id

        return update_json(SESSIONS_FILE, {"sessions": {}}, updater, "sessions")

    def end(self, session_id):
        def updater(data):
            return data.setdefault("sessions", {}).pop(session_id, None)

        return update_json(SESSIONS_FILE, {"sessions": {}}, updater, "sessions")

    def get(self, session_id):
        if not session_id:
            return None
        return self._sessions().get(session_id)

    def list_active(self):
        items = sorted(self._sessions().items(),
                       key=lambda kv: kv[1].get("login_time", 0))
        return [dict(session_id=sid, **info) for sid, info in items]
