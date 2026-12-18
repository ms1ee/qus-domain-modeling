"""Shared session registry stored in temp/sessions.json.

All access is serialized through a lock file so that several client
processes can safely share the registry.
"""
import os
import time
import uuid

from distributed_fs.errors import FsError
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.locking import FileLock
from distributed_fs.paths import SESSIONS_FILE


class SessionManager:
    """Manages login sessions shared by all client processes."""

    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    @staticmethod
    def _pid_alive(pid):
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

    def _is_live(self, session):
        return (
            isinstance(session, dict)
            and session.get("login_status") == "online"
            and self._pid_alive(session.get("pid"))
        )

    def _transact(self, action):
        lock = FileLock("sessions", owner="session-manager")
        if not lock.acquire(wait_seconds=5.0):
            raise FsError("Session store is busy. Please retry later.")
        try:
            data = read_json(SESSIONS_FILE, {})
            stored = data.get("sessions", {}) if isinstance(data, dict) else {}
            if not isinstance(stored, dict):
                stored = {}
            sessions = {sid: s for sid, s in stored.items() if self._is_live(s)}
            result = action(sessions)
            write_json(SESSIONS_FILE, {"sessions": sessions})
            return result
        finally:
            lock.release()

    def open_session(self, username, client_id, pid):
        """Create a session. Raises FsError when the client limit is reached."""

        def action(sessions):
            if len(sessions) >= self.max_clients:
                raise FsError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "pid": pid,
                "login_status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            return session_id

        return self._transact(action)

    def close_session(self, session_id):
        """Remove a session. Returns True if it existed."""
        return self._transact(lambda sessions: sessions.pop(session_id, None) is not None)

    def get_session(self, session_id):
        """Return the session dict or None."""
        return self._transact(lambda sessions: sessions.get(session_id))

    def active_sessions(self):
        """Return a copy of all live sessions keyed by session ID."""
        return self._transact(lambda sessions: dict(sessions))
