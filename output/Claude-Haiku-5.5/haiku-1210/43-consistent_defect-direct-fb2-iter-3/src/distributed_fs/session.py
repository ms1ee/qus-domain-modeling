"""Shared session registry stored in temp/sessions.json."""
import os
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.filelock import acquire_or_raise
from distributed_fs.jsonstore import load_json, save_json
from distributed_fs.paths import SESSIONS_FILE

SESSION_LOCK = "sessions"
BUSY_MESSAGE = "System busy, please retry later."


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


class SessionManager:
    def __init__(self, max_clients, timeout):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)

    def _load(self):
        """Load sessions, dropping those whose owning process no longer exists."""
        data = load_json(SESSIONS_FILE, {})
        if not isinstance(data, dict):
            return {}
        return {
            sid: info
            for sid, info in data.items()
            if isinstance(info, dict) and _pid_alive(info.get("pid"))
        }

    def create(self, username):
        with acquire_or_raise(SESSION_LOCK, self.timeout, 5.0, BUSY_MESSAGE):
            sessions = self._load()
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            pid = os.getpid()
            sessions[session_id] = {
                "client_id": f"client_{pid}",
                "username": username,
                "pid": pid,
                "status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            save_json(SESSIONS_FILE, sessions)
            return session_id

    def remove(self, session_id):
        with acquire_or_raise(SESSION_LOCK, self.timeout, 5.0, BUSY_MESSAGE):
            sessions = self._load()
            sessions.pop(session_id, None)
            save_json(SESSIONS_FILE, sessions)

    def get(self, session_id):
        if not session_id:
            return None
        return self._load().get(session_id)

    def count(self):
        return len(self._load())
