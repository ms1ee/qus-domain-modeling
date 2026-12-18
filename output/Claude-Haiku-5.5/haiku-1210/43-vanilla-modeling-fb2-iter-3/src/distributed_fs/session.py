"""Shared session table (temp/sessions.json), protected by an inter-process lock."""
import os
import uuid

from distributed_fs.filelock import FileLock
from distributed_fs.paths import SESSION_LOCK_FILE, SESSIONS_FILE
from distributed_fs.utils import FSError, now_iso, read_json, write_json


def _pid_alive(pid):
    if pid <= 0:
        return False
    if os.name == "nt":
        return True  # os.kill is unsafe on Windows; assume alive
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
    def __init__(self, max_clients):
        self.max_clients = max_clients

    @staticmethod
    def _load():
        data = read_json(SESSIONS_FILE, None)
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
            data = {"sessions": {}}
        return data

    @staticmethod
    def _prune(data):
        dead = [sid for sid, rec in data["sessions"].items()
                if not _pid_alive(int(rec.get("pid", 0)))]
        for sid in dead:
            del data["sessions"][sid]
        return bool(dead)

    def create_session(self, username, client_id, pid):
        with FileLock(SESSION_LOCK_FILE):
            data = self._load()
            self._prune(data)
            if len(data["sessions"]) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            data["sessions"][session_id] = {
                "session_id": session_id,
                "username": username,
                "client_id": client_id,
                "pid": pid,
                "login_status": "online",
                "login_time": now_iso(),
            }
            write_json(SESSIONS_FILE, data)
            return session_id

    def get_session(self, session_id):
        with FileLock(SESSION_LOCK_FILE):
            data = self._load()
            if self._prune(data):
                write_json(SESSIONS_FILE, data)
            return data["sessions"].get(session_id)

    def remove_session(self, session_id):
        with FileLock(SESSION_LOCK_FILE):
            data = self._load()
            data["sessions"].pop(session_id, None)
            self._prune(data)
            write_json(SESSIONS_FILE, data)

    def active_sessions(self):
        with FileLock(SESSION_LOCK_FILE):
            data = self._load()
            if self._prune(data):
                write_json(SESSIONS_FILE, data)
            return sorted(data["sessions"].values(), key=lambda r: r["login_time"])
