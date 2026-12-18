"""Shared session registry stored in temp/sessions.json (max concurrent clients)."""
import os
import time
import uuid

from distributed_fs.config import TEMP_DIR, load_json, save_json
from distributed_fs.file_lock import acquire_with_wait

SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SESSIONS_LOCK = os.path.join(TEMP_DIR, "sessions.lock")


def _pid_alive(pid):
    if not pid:
        return False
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
    def __init__(self, max_clients, path=SESSIONS_FILE, lock_path=SESSIONS_LOCK, timeout=60):
        self.max_clients = int(max_clients)
        self.path = path
        self.lock_path = lock_path
        self.timeout = timeout

    def _load_sessions(self):
        data = load_json(self.path, {"sessions": {}})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return sessions if isinstance(sessions, dict) else {}

    def _prune(self, sessions):
        for session_id in list(sessions):
            if not _pid_alive(sessions[session_id].get("pid")):
                del sessions[session_id]

    def _mutate(self, func):
        lock = acquire_with_wait(self.lock_path, f"pid={os.getpid()}", self.timeout)
        try:
            sessions = self._load_sessions()
            self._prune(sessions)
            result = func(sessions)
            save_json(self.path, {"sessions": sessions})
            return result
        finally:
            lock.release()

    def create(self, username):
        """Create a session. Returns (session_id, client_id) or None if full."""
        def func(sessions):
            if len(sessions) >= self.max_clients:
                return None
            used = {info.get("client_id") for info in sessions.values()}
            client_id = next(i for i in range(1, self.max_clients + 1) if i not in used)
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "username": username,
                "client_id": client_id,
                "login_status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "pid": os.getpid(),
            }
            return session_id, client_id
        return self._mutate(func)

    def remove(self, session_id):
        return self._mutate(lambda sessions: sessions.pop(session_id, None))

    def get(self, session_id):
        if not session_id:
            return None
        info = self._load_sessions().get(session_id)
        return dict(info) if info else None

    def active(self):
        result = []
        for session_id, info in self._load_sessions().items():
            if _pid_alive(info.get("pid")):
                entry = dict(info)
                entry["session_id"] = session_id
                result.append(entry)
        return result
