"""Session management shared by all client processes through a JSON file."""
import uuid
from contextlib import contextmanager
from datetime import datetime

from distributed_fs import locks, paths
from distributed_fs.config_store import read_json, write_json
from distributed_fs.errors import FSError

_RESOURCE = "sessions"


class SessionManager:
    def __init__(self, max_clients, lock_timeout=locks.DEFAULT_TIMEOUT):
        self.max_clients = int(max_clients)
        self.lock_timeout = lock_timeout

    @contextmanager
    def _guard(self):
        with locks.held(_RESOURCE, "session-manager", wait=5.0,
                        timeout=self.lock_timeout) as acquired:
            if not acquired:
                raise FSError("System is busy, please retry later.")
            yield

    @staticmethod
    def _load():
        data = read_json(paths.SESSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _save(sessions):
        write_json(paths.SESSIONS_FILE, sessions)

    def create(self, username, client_id):
        with self._guard():
            sessions = self._load()
            online = [s for s in sessions.values() if s.get("status") == "online"]
            if len(online) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "username": username,
                "client_id": client_id,
                "status": "online",
                "login_time": datetime.now().isoformat(timespec="seconds"),
            }
            self._save(sessions)
            return session_id

    def get(self, session_id):
        with self._guard():
            session = self._load().get(session_id)
            return session if isinstance(session, dict) else None

    def remove(self, session_id):
        with self._guard():
            sessions = self._load()
            session = sessions.pop(session_id, None)
            self._save(sessions)
            return session

    def active_count(self):
        with self._guard():
            sessions = self._load()
            return sum(1 for s in sessions.values() if s.get("status") == "online")

    def clear_all(self):
        with self._guard():
            self._save({})
