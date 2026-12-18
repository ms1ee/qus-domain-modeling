"""Shared session registry (temp/sessions.json) for multi-process clients."""
import os
import time
import uuid

from distributed_fs.config import SESSIONS_FILE
from distributed_fs.errors import FSError
from distributed_fs.locking import named_lock
from distributed_fs.utils import atomic_write_json, read_json


def _pid_alive(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        # Process liveness probing via os.kill is unsafe on Windows.
        return True
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class SessionRegistry:
    """Tracks online clients in a JSON file shared by all processes."""

    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    @staticmethod
    def _lock():
        return named_lock("sessions", timeout=5.0,
                          busy_message="Session store is busy. Please retry later.")

    @staticmethod
    def _load():
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return sessions if isinstance(sessions, dict) else {}

    @staticmethod
    def _save(sessions):
        atomic_write_json(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _prune(sessions):
        dead = [sid for sid, info in sessions.items() if not _pid_alive(info.get("pid"))]
        for sid in dead:
            del sessions[sid]
        return sessions

    def create(self, username):
        """Register a new online session. Returns (session_id, client_id)."""
        with self._lock():
            sessions = self._prune(self._load())
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            used = {info.get("client_id") for info in sessions.values()}
            free = [i for i in range(1, self.max_clients + 1) if i not in used]
            if not free:
                raise FSError("Maximum number of clients reached.")
            client_id = free[0]
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "pid": os.getpid(),
                "status": "online",
                "login_time": time.time(),
            }
            self._save(sessions)
        return session_id, client_id

    def get(self, session_id):
        if not session_id:
            return None
        info = self._load().get(session_id)
        if not isinstance(info, dict) or info.get("status") != "online":
            return None
        return info

    def remove(self, session_id):
        with self._lock():
            sessions = self._load()
            sessions.pop(session_id, None)
            self._save(sessions)

    def active(self):
        """List online sessions sorted by client id."""
        sessions = self._prune(self._load())
        items = sorted(sessions.items(), key=lambda kv: kv[1].get("client_id", 0))
        return [dict(info, session_id=sid) for sid, info in items]
