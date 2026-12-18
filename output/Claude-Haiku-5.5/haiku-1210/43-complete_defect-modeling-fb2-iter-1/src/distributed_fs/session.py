"""Session management shared by all client processes through temp/sessions.json."""

import os
import uuid

from distributed_fs.common import (MAX_CLIENTS_MESSAGE, DFSError, SESSIONS_FILE,
                                   current_client_id, now_iso, read_json,
                                   write_json_atomic)
from distributed_fs.filelock import FileLock


def _pid_alive(pid):
    """Best-effort check whether a process is still running."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        # Signal 0 is not a safe liveness probe on Windows; assume alive.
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
    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    @staticmethod
    def _lock():
        return FileLock("sessions", owner=current_client_id())

    @staticmethod
    def _load_pruned():
        """Load sessions and drop entries whose process no longer exists.

        Must be called while holding the sessions lock.
        """
        sessions = read_json(SESSIONS_FILE, {})
        if not isinstance(sessions, dict):
            sessions = {}
        pruned = {sid: rec for sid, rec in sessions.items()
                  if isinstance(rec, dict) and _pid_alive(rec.get("pid"))}
        if len(pruned) != len(sessions):
            write_json_atomic(SESSIONS_FILE, pruned)
        return pruned

    def create(self, username):
        """Create a session for username. Enforces the maximum number of clients."""
        with self._lock():
            sessions = self._load_pruned()
            if len(sessions) >= self.max_clients:
                raise DFSError(MAX_CLIENTS_MESSAGE)
            session_id = uuid.uuid4().hex
            record = {
                "session_id": session_id,
                "client_id": current_client_id(),
                "pid": os.getpid(),
                "username": username,
                "login_status": "online",
                "login_time": now_iso(),
            }
            sessions[session_id] = record
            write_json_atomic(SESSIONS_FILE, sessions)
            return session_id, dict(record)

    def get(self, session_id):
        with self._lock():
            record = self._load_pruned().get(session_id)
            return dict(record) if record else None

    def remove(self, session_id):
        with self._lock():
            sessions = self._load_pruned()
            if session_id in sessions:
                del sessions[session_id]
                write_json_atomic(SESSIONS_FILE, sessions)

    def list_active(self):
        with self._lock():
            records = [dict(r) for r in self._load_pruned().values()]
        return sorted(records, key=lambda r: r.get("login_time", ""))
