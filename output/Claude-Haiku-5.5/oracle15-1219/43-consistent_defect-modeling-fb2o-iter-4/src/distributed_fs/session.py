"""Shared session table stored in temp/sessions.json.

The table is shared by all client processes and guarded by a file lock. Sessions
whose owning process has exited are pruned automatically.
"""

import os
import uuid
from datetime import datetime

from distributed_fs.config import MAX_CLIENTS, SESSIONS_FILE, TEMP_DIR, client_id_for_pid, read_json, write_json
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock

SESSION_LOCK_FILE = os.path.join(TEMP_DIR, "sessions.lock")


def pid_alive(pid):
    """Return True when a process with this pid is running."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        # Process liveness is not cheaply checkable with the standard library on Windows.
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


def _prune(sessions):
    for session_id in list(sessions):
        pid = sessions[session_id].get("pid", -1)
        if not pid_alive(pid):
            del sessions[session_id]


class SessionManager:
    def __init__(self, max_clients=MAX_CLIENTS):
        self.max_clients = max_clients
        self._lock = FileLock(SESSION_LOCK_FILE, owner=str(os.getpid()))

    @staticmethod
    def _load():
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    @staticmethod
    def _save(sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    def _mutate(self, mutate):
        if not self._lock.acquire(wait=5.0):
            raise FSError("Session store is busy, please retry later.")
        try:
            sessions = self._load()
            _prune(sessions)
            result = mutate(sessions)
            self._save(sessions)
            return result
        finally:
            self._lock.release()

    def create(self, username, pid):
        """Create an online session. Raises FSError when the client limit is reached."""

        def mutate(sessions):
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "username": username,
                "client_id": client_id_for_pid(pid),
                "pid": pid,
                "login_status": "online",
                "login_time": datetime.now().isoformat(timespec="seconds"),
            }
            return session_id

        return self._mutate(mutate)

    def get(self, session_id):
        if not session_id:
            return None
        session = self._load().get(session_id)
        if not isinstance(session, dict) or not pid_alive(session.get("pid", -1)):
            return None
        return dict(session)

    def remove(self, session_id):
        def mutate(sessions):
            sessions.pop(session_id, None)

        self._mutate(mutate)

    def count_active(self):
        sessions = self._load()
        return sum(1 for s in sessions.values() if pid_alive(s.get("pid", -1)))
