"""Shared session store (temp/sessions.json) protected by a file lock."""
import os
import uuid
from datetime import datetime

from distributed_fs.config import read_json, write_json_atomic
from distributed_fs.locking import FileLock
from distributed_fs.paths import LOCK_TIMEOUT_SECONDS, SESSIONS_FILE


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


class SessionStore:
    """Tracks logged-in clients across processes."""

    def __init__(self, max_clients=3, path=SESSIONS_FILE):
        self.max_clients = int(max_clients)
        self.path = path

    def _lock(self):
        return FileLock("sessions", wait=LOCK_TIMEOUT_SECONDS,
                        busy_message="Session store is busy, please retry later.")

    def _load(self):
        data = read_json(self.path, {})
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _prune(data):
        for session_id in list(data):
            entry = data[session_id]
            if not isinstance(entry, dict) or not _pid_alive(entry.get("pid")):
                del data[session_id]

    def add(self, client_id, username, pid):
        """Register a new session; raise RuntimeError when the client limit is reached."""
        with self._lock():
            data = self._load()
            self._prune(data)
            if len(data) >= self.max_clients:
                raise RuntimeError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            data[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "pid": pid,
                "login_status": "online",
                "login_time": datetime.now().isoformat(timespec="seconds"),
            }
            write_json_atomic(self.path, data)
            return session_id

    def remove(self, session_id):
        """Remove a session; return True if it existed."""
        with self._lock():
            data = self._load()
            if session_id not in data:
                return False
            del data[session_id]
            self._prune(data)
            write_json_atomic(self.path, data)
            return True

    def get(self, session_id):
        """Return the session dictionary if valid, otherwise None."""
        if not session_id:
            return None
        entry = self._load().get(session_id)
        if not isinstance(entry, dict) or not _pid_alive(entry.get("pid")):
            return None
        return dict(entry)

    def active(self):
        """Return the list of currently active sessions."""
        data = self._load()
        return [dict(v) for v in data.values()
                if isinstance(v, dict) and _pid_alive(v.get("pid"))]
