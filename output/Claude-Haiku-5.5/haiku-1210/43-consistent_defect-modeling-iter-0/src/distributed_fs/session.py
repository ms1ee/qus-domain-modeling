"""Shared session store (temp/sessions.json) enforcing the maximum client count."""

import uuid
from datetime import datetime

from distributed_fs.errors import DFSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import SESSIONS_FILE

ONLINE = "online"


class SessionManager:
    def __init__(self, max_clients, timeout):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)

    def _lock(self):
        return FileLock("sessions", timeout=self.timeout, wait=5.0)

    @staticmethod
    def _load():
        data = read_json(SESSIONS_FILE, {"sessions": []})
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), list):
            return []
        return list(data["sessions"])

    @staticmethod
    def _save(sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    def create_session(self, client_id, username):
        with self._lock():
            sessions = self._load()
            active = [s for s in sessions if s.get("login_status") == ONLINE]
            if len(active) >= self.max_clients:
                raise DFSError("Maximum number of clients reached.")
            session = {
                "session_id": uuid.uuid4().hex,
                "client_id": client_id,
                "username": username,
                "login_status": ONLINE,
                "login_time": datetime.now().isoformat(timespec="seconds"),
            }
            sessions.append(session)
            self._save(sessions)
            return dict(session)

    def get_session(self, session_id):
        if not session_id:
            return None
        for session in self._load():
            if session.get("session_id") == session_id and session.get("login_status") == ONLINE:
                return dict(session)
        return None

    def remove_session(self, session_id):
        with self._lock():
            sessions = [s for s in self._load() if s.get("session_id") != session_id]
            self._save(sessions)

    def active_sessions(self):
        return [dict(s) for s in self._load() if s.get("login_status") == ONLINE]
