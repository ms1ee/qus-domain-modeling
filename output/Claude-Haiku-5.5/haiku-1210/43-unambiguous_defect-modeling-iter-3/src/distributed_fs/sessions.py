"""Shared session store (temp/sessions.json) for all client processes."""
import datetime
import os
import uuid

from distributed_fs import config, paths
from distributed_fs.errors import MaxClientsError
from distributed_fs.lock import acquire_lock

SESSIONS_FILE = paths.temp_file("sessions.json")
SESSION_LOCK = "sessions"


def pid_alive(pid):
    """Return True if a process with this PID is still running."""
    if not isinstance(pid, int) or pid <= 0:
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


class SessionStore:
    def __init__(self, timeout=30):
        self.timeout = int(timeout)

    @staticmethod
    def _load():
        data = config.read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions", []) if isinstance(data, dict) else []
        return [s for s in sessions if isinstance(s, dict)]

    @staticmethod
    def _save(sessions):
        config.write_json_atomic(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _live(sessions):
        return [
            s for s in sessions
            if s.get("login_status") == "online" and pid_alive(s.get("pid"))
        ]

    def active_sessions(self):
        return self._live(self._load())

    def find(self, session_id):
        for session in self.active_sessions():
            if session.get("session_id") == session_id:
                return session
        return None

    def register(self, client_id, username, max_clients):
        """Create an online session, enforcing the maximum client count."""
        with acquire_lock(
            SESSION_LOCK,
            self.timeout,
            wait_seconds=self.timeout,
            busy_message="Session store is busy, please retry later.",
        ):
            live = self._live(self._load())
            if len(live) >= int(max_clients):
                raise MaxClientsError()
            entry = {
                "session_id": uuid.uuid4().hex,
                "client_id": str(client_id),
                "pid": os.getpid(),
                "username": username,
                "login_status": "online",
                "login_time": datetime.datetime.now().isoformat(timespec="seconds"),
            }
            live.append(entry)
            self._save(live)
            return entry

    def end(self, session_id):
        """Remove a session (logout / exit)."""
        with acquire_lock(
            SESSION_LOCK,
            self.timeout,
            wait_seconds=self.timeout,
            busy_message="Session store is busy, please retry later.",
        ):
            remaining = [
                s for s in self._live(self._load())
                if s.get("session_id") != session_id
            ]
            self._save(remaining)
