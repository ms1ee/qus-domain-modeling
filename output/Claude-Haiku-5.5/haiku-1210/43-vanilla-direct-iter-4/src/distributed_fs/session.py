"""User authentication and shared session table (temp/sessions.json)."""

import hmac
import os
import time
import uuid

from .config import LOCKS_DIR, SESSIONS_FILE, USERS_FILE, FSError, read_json, write_json
from .filelock import FileLock


def authenticate(username, password):
    users = read_json(USERS_FILE, {}).get("users", {})
    if not isinstance(users, dict):
        return False
    record = users.get(username)
    if not isinstance(record, dict):
        return False
    return hmac.compare_digest(str(record.get("password", "")), str(password))


def pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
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
    def __init__(self, max_clients, path=SESSIONS_FILE):
        self.max_clients = max_clients
        self.path = path
        self.lock = FileLock(os.path.join(LOCKS_DIR, "sessions.lock"))

    def _load(self):
        data = read_json(self.path, {"sessions": {}})
        if not isinstance(data, dict):
            data = {}
        if not isinstance(data.get("sessions"), dict):
            data["sessions"] = {}
        return data

    def _prune(self, data):
        for sid, rec in list(data["sessions"].items()):
            if not pid_alive(rec.get("client_id")):
                del data["sessions"][sid]

    def register(self, username, client_id):
        with self.lock:
            data = self._load()
            self._prune(data)
            active = [s for s in data["sessions"].values() if s.get("status") == "online"]
            if len(active) >= self.max_clients:
                write_json(self.path, data)
                raise FSError("Maximum number of clients reached.")
            sid = uuid.uuid4().hex
            data["sessions"][sid] = {
                "session_id": sid,
                "client_id": client_id,
                "username": username,
                "status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            write_json(self.path, data)
            return sid

    def get(self, session_id):
        return self._load()["sessions"].get(session_id)

    def remove(self, session_id):
        with self.lock:
            data = self._load()
            data["sessions"].pop(session_id, None)
            write_json(self.path, data)

    def active(self):
        data = self._load()
        result = []
        for rec in data["sessions"].values():
            if rec.get("status") == "online" and pid_alive(rec.get("client_id")):
                result.append(rec)
        return result
