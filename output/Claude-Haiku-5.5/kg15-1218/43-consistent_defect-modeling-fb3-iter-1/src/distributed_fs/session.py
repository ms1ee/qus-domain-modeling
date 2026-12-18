"""Session management shared between processes via temp/sessions.json."""

import datetime
import os
import uuid

from distributed_fs.config import SESSIONS_FILE, TEMP_DIR, load_json, save_json
from distributed_fs.locking import FileLock


def pid_alive(pid):
    """Best-effort check whether a process id is still running."""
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
    """Tracks online sessions and enforces the maximum number of clients."""

    def __init__(self, max_clients, timeout=60.0):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)
        self._lock_path = os.path.join(TEMP_DIR, "sessions.lock")

    def _lock(self):
        return FileLock(self._lock_path, timeout=self.timeout, wait=5.0)

    @staticmethod
    def _load():
        data = load_json(SESSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _prune(sessions):
        """Remove offline sessions and sessions whose process has exited."""
        for session_id in list(sessions):
            record = sessions[session_id]
            if not isinstance(record, dict) or record.get("login_status") != "online" \
                    or not pid_alive(record.get("pid")):
                del sessions[session_id]
        return sessions

    def login(self, username, client_id, pid):
        """Create a session. Returns (session_id, None) or (None, error_message)."""
        with self._lock():
            sessions = self._prune(self._load())
            online = [rec for rec in sessions.values() if rec.get("login_status") == "online"]
            if len(online) >= self.max_clients:
                save_json(SESSIONS_FILE, sessions)
                return None, "Maximum number of clients reached."
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "username": username,
                "client_id": client_id,
                "pid": pid,
                "login_status": "online",
                "login_time": datetime.datetime.now().isoformat(timespec="seconds"),
            }
            save_json(SESSIONS_FILE, sessions)
            return session_id, None

    def get(self, session_id):
        if not session_id:
            return None
        sessions = self._prune(self._load())
        return sessions.get(session_id)

    def logout(self, session_id):
        with self._lock():
            sessions = self._prune(self._load())
            if session_id in sessions:
                del sessions[session_id]
            save_json(SESSIONS_FILE, sessions)

    def active_count(self):
        sessions = self._prune(self._load())
        return sum(1 for rec in sessions.values() if rec.get("login_status") == "online")
