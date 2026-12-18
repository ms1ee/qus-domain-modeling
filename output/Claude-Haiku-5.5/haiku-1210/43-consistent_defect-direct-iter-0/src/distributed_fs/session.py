"""Session management shared between client processes through temp/sessions.json."""
import os
import time
import uuid

from distributed_fs.config import TEMP_DIR, load_json, save_json
from distributed_fs.errors import FSError
from distributed_fs.file_lock import FileLock

SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SESSIONS_LOCK_FILE = os.path.join(TEMP_DIR, "sessions.lock")
LOCK_WAIT_SECONDS = 5.0


def _pid_alive(pid):
    """Best-effort check whether a process still exists."""
    if not pid or pid == os.getpid() or os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


class SessionManager:
    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    def _transaction(self, func):
        lock = FileLock(SESSIONS_LOCK_FILE, timeout=60.0)
        if not lock.acquire(wait=LOCK_WAIT_SECONDS):
            raise FSError("System busy, please retry later.")
        try:
            data = load_json(SESSIONS_FILE, {"sessions": {}})
            stored = data.get("sessions", {}) if isinstance(data, dict) else {}
            sessions = {
                key: value
                for key, value in stored.items()
                if isinstance(value, dict)
                and value.get("status") == "online"
                and _pid_alive(value.get("pid"))
            }
            result = func(sessions)
            save_json(SESSIONS_FILE, {"sessions": sessions})
            return result
        finally:
            lock.release()

    def create(self, username, client_id):
        """Create a session; returns the session ID or None when the limit is reached."""
        def add(sessions):
            if len(sessions) >= self.max_clients:
                return None
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "status": "online",
                "login_time": time.time(),
                "pid": os.getpid(),
            }
            return session_id

        return self._transaction(add)

    def get(self, session_id):
        return self._transaction(lambda s: dict(s[session_id]) if session_id in s else None)

    def remove(self, session_id):
        self._transaction(lambda s: s.pop(session_id, None))

    def active_count(self):
        return self._transaction(lambda s: len(s))

    def list_sessions(self):
        return self._transaction(lambda s: [dict(v) for v in s.values()])
