"""User authentication (config/users.json) and shared session store."""

import hmac
import os
import time
import uuid

from distributed_fs import config
from distributed_fs.errors import FSError
from distributed_fs.locks import FileLock


class UserManager:
    """Checks usernames and passwords against config/users.json."""

    def lookup(self, username, password):
        users = config.read_json(config.USERS_FILE, config.DEFAULT_USERS)
        if not isinstance(users, dict):
            users = config.DEFAULT_USERS
        record = users.get(username)
        if not isinstance(record, dict):
            return "unknown_user"
        stored = str(record.get("password", ""))
        if not hmac.compare_digest(stored, str(password)):
            return "wrong_password"
        return "ok"


class SessionManager:
    """Session records kept in the shared temp/sessions.json file."""

    def __init__(self, timeout=30.0):
        self.timeout = float(timeout)

    def _lock(self):
        return FileLock(
            "sessions",
            self.timeout,
            wait=2.0,
            busy_message="Session store is busy. Please retry later.",
        )

    @staticmethod
    def _load():
        data = config.read_json(config.SESSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _save(sessions):
        config.write_json(config.SESSIONS_FILE, sessions)

    @staticmethod
    def _is_alive(session):
        if not isinstance(session, dict) or session.get("status") != "online":
            return False
        pid = session.get("pid")
        if not pid:
            return False
        if pid == os.getpid() or os.name == "nt":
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

    def active(self):
        return [s for s in self._load().values() if self._is_alive(s)]

    def create(self, username, max_clients):
        with self._lock():
            sessions = self._load()
            online = [s for s in sessions.values() if self._is_alive(s)]
            if len(online) >= max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": "client_{}".format(os.getpid()),
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.time(),
            }
            self._save(sessions)
        return session_id

    def end(self, session_id):
        with self._lock():
            sessions = self._load()
            if session_id in sessions:
                sessions[session_id]["status"] = "offline"
                self._save(sessions)

    def get(self, session_id):
        if not session_id:
            return None
        session = self._load().get(session_id)
        if session and self._is_alive(session):
            return session
        return None
