"""Shared session storage for connected client processes (temp/sessions.json)."""
import os
import time
import uuid

from distributed_fs.config_store import read_json, write_json_atomic
from distributed_fs.errors import FSError
from distributed_fs.locks import FileLock
from distributed_fs.paths import SESSIONS_FILE, TEMP_DIR


def _pid_alive(pid):
    """Best-effort check whether a process is still running."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if pid == os.getpid():
        return True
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
    """Tracks active sessions shared by all client processes."""

    def __init__(self, max_clients=3, timeout=30.0):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)
        self.lock_path = os.path.join(TEMP_DIR, "sessions.lock")

    def _lock(self):
        return FileLock(
            self.lock_path,
            stale_after=self.timeout,
            wait=5.0,
            busy_message="Session store is busy, please retry later.",
        )

    def _load(self):
        data = read_json(SESSIONS_FILE, {"sessions": {}})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        if not isinstance(sessions, dict):
            return {}
        alive = {}
        for sid, record in sessions.items():
            if isinstance(record, dict) and _pid_alive(record.get("pid")):
                alive[sid] = record
        return alive

    def _save(self, sessions):
        write_json_atomic(SESSIONS_FILE, {"sessions": sessions})

    def register(self, username):
        """Register a new session; raises FSError when the client limit is reached."""
        with self._lock():
            sessions = self._load()
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            pid = os.getpid()
            session_id = uuid.uuid4().hex
            record = {
                "session_id": session_id,
                "client_id": "client_%d" % pid,
                "pid": pid,
                "username": username,
                "status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            sessions[session_id] = record
            self._save(sessions)
            return dict(record)

    def unregister(self, session_id):
        with self._lock():
            sessions = self._load()
            sessions.pop(session_id, None)
            self._save(sessions)

    def get(self, session_id):
        if not session_id:
            return None
        return self._load().get(session_id)

    def list_active(self):
        records = list(self._load().values())
        return sorted(records, key=lambda r: str(r.get("login_time", "")))
