"""Shared session store (temp/sessions.json) protected by a file lock."""

import os
import uuid

from distributed_fs.errors import FSError
from distributed_fs.locking import run_locked
from distributed_fs.paths import SESSIONS_FILE, now_iso, read_json, write_json_atomic


def pid_alive(pid):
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
    """Tracks logged-in clients across processes."""

    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    @staticmethod
    def _load():
        data = read_json(SESSIONS_FILE, {})
        if not isinstance(data, dict):
            return {}
        sessions = data.get("sessions", {})
        return sessions if isinstance(sessions, dict) else {}

    @staticmethod
    def _save(sessions):
        write_json_atomic(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _prune(sessions):
        for session_id in list(sessions):
            record = sessions[session_id]
            if not isinstance(record, dict) or not pid_alive(record.get("pid")):
                del sessions[session_id]
        return sessions

    def create(self, username, client_id, pid):
        """Register a new online session, enforcing the client limit."""
        def apply():
            sessions = self._prune(self._load())
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.", 403)
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "username": username,
                "client_id": client_id,
                "pid": pid,
                "login_status": "online",
                "login_time": now_iso(),
            }
            self._save(sessions)
            return session_id

        return run_locked("sessions", apply)

    def get(self, session_id):
        """Return the online session record, or None."""
        record = self._load().get(session_id)
        if isinstance(record, dict) and record.get("login_status") == "online":
            return record
        return None

    def remove(self, session_id):
        """Remove a session record."""
        def apply():
            sessions = self._prune(self._load())
            sessions.pop(session_id, None)
            self._save(sessions)

        run_locked("sessions", apply)

    def active_sessions(self):
        """Return a list of active session records (stale ones are pruned)."""
        def apply():
            sessions = self._prune(self._load())
            self._save(sessions)
            return [dict(record) for record in sessions.values()]

        return run_locked("sessions", apply)
