"""Shared session store (temp/sessions.json) used by all client processes."""

import os
import uuid

from distributed_fs.config import SESSIONS_FILE, load_json, now_iso, save_json
from distributed_fs.errors import DFSError
from distributed_fs.locking import ResourceLock

SESSION_RESOURCE = "sessions"
BUSY_MESSAGE = "Session store is busy, please retry later."


def _pid_alive(pid):
    if pid == os.getpid():
        return True
    if os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


class SessionManager:
    def __init__(self, max_clients, timeout):
        self.max_clients = max_clients
        self.timeout = timeout

    @staticmethod
    def _load():
        data = load_json(SESSIONS_FILE, {})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return sessions if isinstance(sessions, dict) else {}

    @staticmethod
    def _prune(sessions):
        """Remove sessions whose owning process no longer exists."""
        for session_id in list(sessions):
            info = sessions[session_id]
            pid = info.get("pid") if isinstance(info, dict) else None
            if not isinstance(pid, int) or not _pid_alive(pid):
                del sessions[session_id]
        return sessions

    def _mutate(self, action):
        lock = ResourceLock(SESSION_RESOURCE, "session-store", self.timeout)
        if not lock.acquire(wait=5.0):
            raise DFSError(BUSY_MESSAGE)
        try:
            sessions = self._prune(self._load())
            result = action(sessions)
            save_json(SESSIONS_FILE, {"sessions": sessions})
            return result
        finally:
            lock.release()

    def register(self, client_id, username):
        def action(sessions):
            if len(sessions) >= self.max_clients:
                raise DFSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "pid": os.getpid(),
                "created_at": now_iso(),
            }
            return session_id

        return self._mutate(action)

    def remove(self, session_id):
        self._mutate(lambda sessions: sessions.pop(session_id, None))

    def get(self, session_id):
        if not session_id:
            return None
        info = self._prune(self._load()).get(session_id)
        return dict(info) if isinstance(info, dict) else None

    def active(self):
        sessions = self._prune(self._load())
        return sorted(
            (dict(info) for info in sessions.values() if isinstance(info, dict)),
            key=lambda item: item.get("created_at", ""),
        )
