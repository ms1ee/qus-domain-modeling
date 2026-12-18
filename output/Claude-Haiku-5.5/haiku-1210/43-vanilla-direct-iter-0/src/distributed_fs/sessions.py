"""Shared session registry stored in temp/sessions.json."""

import os
import time
import uuid

from distributed_fs.errors import SessionError
from distributed_fs.filelock import FileLock
from distributed_fs.paths import SESSIONS_FILE, read_json, write_json


def _pid_alive(pid):
    """Best-effort liveness check; on non-POSIX systems sessions are assumed alive."""
    if os.name != "posix" or not isinstance(pid, int) or pid <= 0:
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


class SessionManager:
    """Keeps track of logged-in clients across processes."""

    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    def _load(self):
        data = read_json(SESSIONS_FILE, {"sessions": {}})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    def _store(self, sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _prune(sessions):
        for session_id in list(sessions):
            if not _pid_alive(sessions[session_id].get("pid")):
                del sessions[session_id]

    def _modify(self, mutate):
        with FileLock("sessions"):
            sessions = self._load()
            self._prune(sessions)
            try:
                return mutate(sessions)
            finally:
                self._store(sessions)

    def login(self, username, client_id):
        def mutate(sessions):
            if len(sessions) >= self.max_clients:
                raise SessionError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "status": "online",
                "login_time": time.time(),
                "pid": os.getpid(),
            }
            return session_id

        return self._modify(mutate)

    def get(self, session_id):
        return self._load().get(session_id)

    def logout(self, session_id):
        def mutate(sessions):
            return sessions.pop(session_id, None)

        return self._modify(mutate)

    def active_sessions(self):
        def mutate(sessions):
            return [dict(value, session_id=key) for key, value in sessions.items()]

        return self._modify(mutate)
