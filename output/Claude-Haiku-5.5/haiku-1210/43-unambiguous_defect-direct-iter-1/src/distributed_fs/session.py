"""Session registry and user authentication.

Sessions are stored in the shared temp/sessions.json file and protected by a file lock.
"""
import uuid

from distributed_fs.concurrency import FileLock
from distributed_fs.settings import SESSIONS_FILE, USERS_FILE, read_json, write_json_atomic


class SessionManager:
    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    def authenticate(self, username, password):
        users = read_json(USERS_FILE, {})
        users = users.get("users", {}) if isinstance(users, dict) else {}
        return username in users and users[username] == password

    def _load(self):
        data = read_json(SESSIONS_FILE, {})
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
            data = {"sessions": {}}
        return data

    def _registry_lock(self):
        return FileLock(
            "sessions",
            stale_after=30,
            wait=5,
            error_message="Session registry is busy, please retry later.",
        )

    def register(self, username, cache_dir):
        """Create a session. Returns (session_id, client_id) or (None, None) when full."""
        with self._registry_lock():
            data = self._load()
            sessions = data["sessions"]
            online = [s for s in sessions.values() if s.get("status") == "online"]
            if len(online) >= self.max_clients:
                return None, None
            used = {s.get("client_id") for s in online}
            client_id = next((i for i in range(1, self.max_clients + 1) if i not in used), None)
            if client_id is None:
                return None, None
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "status": "online",
                "cache_dir": cache_dir,
                "login_time": __import__("time").time(),
            }
            write_json_atomic(SESSIONS_FILE, data)
        return session_id, client_id

    def get(self, session_id):
        if not session_id:
            return None
        session = self._load()["sessions"].get(session_id)
        if isinstance(session, dict) and session.get("status") == "online":
            return session
        return None

    def unregister(self, session_id):
        with self._registry_lock():
            data = self._load()
            if session_id in data["sessions"]:
                data["sessions"].pop(session_id)
                write_json_atomic(SESSIONS_FILE, data)

    def active(self):
        sessions = [
            s for s in self._load()["sessions"].values()
            if isinstance(s, dict) and s.get("status") == "online"
        ]
        return sorted(sessions, key=lambda s: s.get("client_id", 0))
