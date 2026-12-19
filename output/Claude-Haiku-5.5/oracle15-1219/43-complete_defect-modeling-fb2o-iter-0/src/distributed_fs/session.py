"""Shared session store (login state of all client processes)."""

import os
import time
import uuid

from distributed_fs.config import read_json, write_json
from distributed_fs.errors import FSError
from distributed_fs.locking import ResourceLock
from distributed_fs.paths import SESSIONS_FILE

MAX_CLIENTS_MESSAGE = "Maximum number of clients reached."


class SessionManager:
    """Tracks online sessions in temp/sessions.json, guarded by a file lock."""

    def __init__(self, max_clients, timeout):
        self.max_clients = int(max_clients)
        self.timeout = int(timeout)

    def _lock(self):
        return ResourceLock(
            "sessions",
            timeout=self.timeout,
            busy_message="Session store is busy, please retry later.",
            wait=5.0,
        )

    @staticmethod
    def _load():
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return sessions if isinstance(sessions, dict) else {}

    @staticmethod
    def _save(sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _pid_alive(pid):
        if not isinstance(pid, int) or pid <= 0:
            return False
        if os.name == "nt":
            return True
        try:
            os.kill(pid, 0)
        except PermissionError:
            return True
        except OSError:
            return False
        return True

    def _live_sessions(self, sessions):
        return {
            sid: s for sid, s in sessions.items()
            if isinstance(s, dict) and self._pid_alive(s.get("pid"))
        }

    def create(self, username, client_id):
        with self._lock():
            sessions = self._live_sessions(self._load())
            online = [s for s in sessions.values() if s.get("login_status") == "online"]
            if len(online) >= self.max_clients:
                raise FSError(MAX_CLIENTS_MESSAGE)
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "pid": os.getpid(),
            }
            self._save(sessions)
            return session_id

    def get(self, session_id):
        if not session_id:
            return None
        session = self._load().get(session_id)
        if not isinstance(session, dict) or session.get("login_status") != "online":
            return None
        if not self._pid_alive(session.get("pid")):
            return None
        return session

    def active(self):
        return [
            s for s in self._load().values()
            if isinstance(s, dict) and s.get("login_status") == "online"
            and self._pid_alive(s.get("pid"))
        ]

    def remove(self, session_id):
        with self._lock():
            sessions = self._load()
            sessions.pop(session_id, None)
            self._save(sessions)

    def clear(self):
        with self._lock():
            self._save({})
