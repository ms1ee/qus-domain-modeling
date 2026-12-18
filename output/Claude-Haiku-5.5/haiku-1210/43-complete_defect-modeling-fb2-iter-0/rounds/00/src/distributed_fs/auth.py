"""User authentication (config/users.json) and shared session management."""
import uuid

from distributed_fs.config import OPERATION_TIMEOUT, SESSION_FILE, USERS_CONFIG_FILE
from distributed_fs.errors import FSError
from distributed_fs.fsutil import pid_alive, read_json, write_json_atomic, now_iso
from distributed_fs.lock import ResourceLock

CREDENTIAL_OK = "OK"
UNKNOWN_USER = "UNKNOWN_USER"
WRONG_PASSWORD = "WRONG_PASSWORD"


class UserStore:
    """Reads user credentials from the configuration file."""

    def __init__(self, path=USERS_CONFIG_FILE):
        self.path = path

    def _users(self):
        data = read_json(self.path, {})
        users = data.get("users", {}) if isinstance(data, dict) else {}
        return users if isinstance(users, dict) else {}

    def check_credentials(self, username, password):
        users = self._users()
        if username not in users:
            return UNKNOWN_USER
        record = users[username]
        stored = record.get("password") if isinstance(record, dict) else None
        if stored is not None and stored == password:
            return CREDENTIAL_OK
        return WRONG_PASSWORD

    def usernames(self):
        return sorted(self._users().keys())


class SessionStore:
    """Session records shared between client processes through temp/sessions.json."""

    def __init__(self, path=SESSION_FILE):
        self.path = path

    def _load(self):
        data = read_json(self.path, {})
        return data if isinstance(data, dict) else {}

    def _save(self, sessions):
        write_json_atomic(self.path, sessions)

    @staticmethod
    def _prune(sessions):
        return {
            sid: entry
            for sid, entry in sessions.items()
            if isinstance(entry, dict)
            and entry.get("login_status") == "online"
            and pid_alive(entry.get("pid"))
        }

    def login(self, client_id, pid, username, max_clients):
        lock = ResourceLock("sessions", client_id, timeout=OPERATION_TIMEOUT, wait=5.0)
        if not lock.acquire():
            raise FSError("Session store is busy, please retry later.")
        try:
            sessions = self._prune(self._load())
            if len(sessions) >= int(max_clients):
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "pid": pid,
                "login_status": "online",
                "login_time": now_iso(),
            }
            self._save(sessions)
            return session_id
        finally:
            lock.release()

    def get(self, session_id):
        entry = self._load().get(session_id)
        if (
            isinstance(entry, dict)
            and entry.get("login_status") == "online"
            and pid_alive(entry.get("pid"))
        ):
            return entry
        return None

    def logout(self, session_id):
        lock = ResourceLock("sessions", session_id, timeout=OPERATION_TIMEOUT, wait=5.0)
        if not lock.acquire():
            raise FSError("Session store is busy, please retry later.")
        try:
            sessions = self._load()
            entry = sessions.get(session_id)
            if isinstance(entry, dict):
                entry["login_status"] = "offline"
                self._save(sessions)
                return True
            return False
        finally:
            lock.release()

    def active_sessions(self):
        return list(self._prune(self._load()).values())
