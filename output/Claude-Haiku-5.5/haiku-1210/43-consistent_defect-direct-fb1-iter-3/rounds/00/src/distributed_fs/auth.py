"""User authentication and shared session management."""

import os
import time
import uuid

from distributed_fs import oplog, settings
from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json, update_json
from distributed_fs.locking import LockBusyError

_SESSION_TIMEOUT = 10.0
_STALE_AFTER = 60.0


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":  # os.kill is not a safe probe on Windows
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
    """Keeps session records in a shared JSON file guarded by a file lock."""

    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    def _update(self, mutator):
        try:
            return update_json(
                settings.SESSIONS_FILE,
                settings.SESSIONS_LOCK,
                mutator,
                timeout=_SESSION_TIMEOUT,
                stale_after=_STALE_AFTER,
            )
        except LockBusyError:
            raise FSError("System is busy, please retry later.")

    def open_session(self, username, password, client_id):
        users = settings.load_users()
        if username not in users:
            oplog.record(username, "LOGIN_FAILED", "-", "FAILED", "unknown user")
            raise FSError("Login failed: unknown user.")
        if users[username] != password:
            oplog.record(username, "LOGIN_FAILED", "-", "FAILED", "incorrect password")
            raise FSError("Login failed: incorrect password.")

        session_id = uuid.uuid4().hex

        def mutate(data):
            sessions = data.setdefault("sessions", {})
            for sid in list(sessions):
                if not _pid_alive(sessions[sid].get("pid")):
                    del sessions[sid]
            active = sum(1 for s in sessions.values() if s.get("status") == "online")
            if active >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.time(),
            }

        try:
            self._update(mutate)
        except FSError as exc:
            oplog.record(username, "LOGIN_FAILED", "-", "FAILED", str(exc))
            raise
        oplog.record(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client={client_id}")
        return session_id

    def get_session(self, session_id):
        if not session_id:
            return None
        data = read_json(settings.SESSIONS_FILE, dict)
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions.get(session_id)

    def close_session(self, session_id):
        def mutate(data):
            return data.setdefault("sessions", {}).pop(session_id, None)

        return self._update(mutate)

    def active_count(self):
        data = read_json(settings.SESSIONS_FILE, dict)
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sum(
            1
            for s in sessions.values()
            if s.get("status") == "online" and _pid_alive(s.get("pid"))
        )

    def reset(self):
        self._update(lambda data: data.clear())
