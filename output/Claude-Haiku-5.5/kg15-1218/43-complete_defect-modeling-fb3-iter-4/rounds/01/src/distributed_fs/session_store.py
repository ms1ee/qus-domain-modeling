"""Shared session store (JSON file in temp/) protected by a file lock."""
import os
import time
import uuid

from distributed_fs.errors import FileSystemError
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.lock import FileLock

LOCK_WAIT_SECONDS = 5.0


def _pid_alive(pid):
    if not isinstance(pid, int):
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
    """Tracks logged-in clients shared across processes."""

    def __init__(self, path, lock_dir, timeout_seconds):
        self.path = path
        self.lock_dir = lock_dir
        self.timeout_seconds = timeout_seconds

    def _run_locked(self, action):
        lock = FileLock("sessions", self.lock_dir, self.timeout_seconds)
        if not lock.acquire(wait_seconds=LOCK_WAIT_SECONDS):
            raise FileSystemError("Session store is busy. Please retry later.", 423)
        try:
            return action()
        finally:
            lock.release()

    def _load(self):
        data = read_json(self.path, {})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return dict(sessions) if isinstance(sessions, dict) else {}

    def _save(self, sessions):
        write_json(self.path, {"sessions": sessions})

    @staticmethod
    def _prune(sessions):
        return {
            sid: s
            for sid, s in sessions.items()
            if isinstance(s, dict)
            and s.get("login_status") == "online"
            and _pid_alive(s.get("pid"))
        }

    def open_session(self, username, max_clients):
        """Open a session. Returns (session_id, client_id) or None if full."""

        def action():
            sessions = self._prune(self._load())
            online = list(sessions.values())
            used = {s.get("client_id") for s in online}
            client_id = None
            if len(online) < max_clients:
                for i in range(1, max_clients + 1):
                    candidate = f"client{i}"
                    if candidate not in used:
                        client_id = candidate
                        break
            if client_id is None:
                self._save(sessions)
                return None
            session_id = f"sess-{uuid.uuid4().hex}"
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "pid": os.getpid(),
            }
            self._save(sessions)
            return session_id, client_id

        return self._run_locked(action)

    def get_session(self, session_id):
        sessions = self._prune(self._load())
        session = sessions.get(session_id)
        return dict(session) if session else None

    def close_session(self, session_id):
        def action():
            sessions = self._load()
            sessions.pop(session_id, None)
            self._save(self._prune(sessions))

        self._run_locked(action)

    def online_sessions(self):
        sessions = self._prune(self._load())
        return [dict(s) for s in sessions.values()]
