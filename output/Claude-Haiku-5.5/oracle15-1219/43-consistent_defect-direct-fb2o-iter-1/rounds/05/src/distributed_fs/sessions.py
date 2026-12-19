"""Shared session table stored in temp/sessions.json."""
import os
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.jsonio import read_json, write_json_atomic
from distributed_fs.locks import FileLock
from distributed_fs.paths import TEMP_DIR

SESSION_FILE = os.path.join(TEMP_DIR, "sessions.json")
_LOCK_NAME = "sessions"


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
    """Tracks online clients in a shared JSON file protected by a file lock."""

    def __init__(self, max_clients=3):
        self.max_clients = int(max_clients)

    def _load(self):
        data = read_json(SESSION_FILE, {"sessions": {}})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        alive = {}
        for sid, info in sessions.items():
            if isinstance(info, dict) and _pid_alive(info.get("pid")):
                alive[sid] = info
        return {"sessions": alive}

    def _save(self, data):
        write_json_atomic(SESSION_FILE, data)

    def create(self, username, pid):
        """Create a session and return (session_id, client_id)."""
        with FileLock(_LOCK_NAME, exclusive=True, timeout=5.0):
            data = self._load()
            sessions = data["sessions"]
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            used = {info.get("client_id") for info in sessions.values()}
            client_id = next(i for i in range(1, self.max_clients + 1) if i not in used)
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": pid,
                "login_time": time.time(),
            }
            self._save(data)
            return session_id, client_id

    def remove(self, session_id):
        """Delete a session from the shared table."""
        with FileLock(_LOCK_NAME, exclusive=True, timeout=5.0):
            data = self._load()
            data["sessions"].pop(session_id, None)
            self._save(data)

    def get(self, session_id):
        """Return a copy of the session information, or None."""
        if not session_id:
            return None
        with FileLock(_LOCK_NAME, exclusive=True, timeout=5.0):
            data = self._load()
            info = data["sessions"].get(session_id)
            self._save(data)
            return dict(info) if info else None

    def count(self):
        """Return the number of active sessions."""
        with FileLock(_LOCK_NAME, exclusive=True, timeout=5.0):
            data = self._load()
            self._save(data)
            return len(data["sessions"])
