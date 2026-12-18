"""User authentication (config/users.json) and shared session management."""

import secrets
import time
import uuid

from distributed_fs.errors import DFSError
from distributed_fs.fsutil import pid_alive, read_json
from distributed_fs.settings import USERS_FILE


class UserStore:
    """Reads user credentials from the configuration file."""

    def __init__(self, path=USERS_FILE):
        self.path = path

    def _users(self):
        data = read_json(self.path, {})
        return data if isinstance(data, dict) else {}

    def check(self, username, password):
        """Return "OK", "NO_USER" or "BAD_PASSWORD"."""
        record = self._users().get(username)
        if not isinstance(record, dict):
            return "NO_USER"
        stored = str(record.get("password", ""))
        if not secrets.compare_digest(stored.encode("utf-8"), str(password).encode("utf-8")):
            return "BAD_PASSWORD"
        return "OK"


class SessionManager:
    """Tracks logged-in clients in a shared JSON file, enforcing the client limit."""

    def __init__(self, store, max_clients):
        self.store = store
        self.max_clients = int(max_clients)

    @staticmethod
    def _prune(data):
        dead = [
            sid
            for sid, record in data.items()
            if not isinstance(record, dict) or not pid_alive(record.get("pid"))
        ]
        for sid in dead:
            data.pop(sid, None)

    def login(self, username, client_id, pid):
        session_id = uuid.uuid4().hex
        record = {
            "session_id": session_id,
            "username": username,
            "client_id": client_id,
            "pid": pid,
            "login_status": "online",
            "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
        }

        def mutate(data):
            self._prune(data)
            if len(data) >= self.max_clients:
                raise DFSError("Maximum number of clients reached.")
            data[session_id] = record

        self.store.update(mutate)
        return session_id

    def get(self, session_id):
        if not session_id:
            return None
        record = self.store.read().get(session_id)
        if not isinstance(record, dict) or not pid_alive(record.get("pid")):
            return None
        return record

    def logout(self, session_id):
        def mutate(data):
            data.pop(session_id, None)

        self.store.update(mutate)

    def active(self):
        data = self.store.read()
        return [
            record
            for record in data.values()
            if isinstance(record, dict) and pid_alive(record.get("pid"))
        ]
