"""Shared session table (temp/sessions.json) protected by a file lock."""
import os
import time
import uuid

from distributed_fs.config import TEMP_DIR, file_lock, read_json, write_json
from distributed_fs.errors import FSError

MAX_CLIENTS_MESSAGE = "Maximum number of clients reached."


def _pid_alive(pid):
    if pid is None:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        return True
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (OSError, ValueError):
        return False
    return True


class SessionManager:
    """Tracks online sessions across processes."""

    def __init__(self, max_clients):
        self.max_clients = int(max_clients)
        self.path = os.path.join(TEMP_DIR, "sessions.json")

    def _load(self):
        data = read_json(self.path, {"sessions": {}})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        if not isinstance(sessions, dict):
            return {}
        return {
            sid: info for sid, info in sessions.items()
            if isinstance(info, dict) and _pid_alive(info.get("pid"))
        }

    def _save(self, sessions):
        write_json(self.path, {"sessions": sessions})

    def register(self, username, client_id):
        """Create a new online session; raises FSError when the client limit is reached."""
        with file_lock("sessions"):
            sessions = self._load()
            if len(sessions) >= self.max_clients:
                raise FSError(MAX_CLIENTS_MESSAGE)
            session_id = f"{client_id}-{uuid.uuid4().hex[:12]}"
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "pid": os.getpid(),
                "status": "online",
                "login_time": time.time(),
            }
            self._save(sessions)
            return session_id

    def unregister(self, session_id):
        with file_lock("sessions"):
            sessions = self._load()
            sessions.pop(session_id, None)
            self._save(sessions)

    def get(self, session_id):
        if session_id is None:
            return None
        return self._load().get(session_id)

    def active(self):
        return self._load()
