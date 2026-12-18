"""Session management shared through the temp/sessions.json file."""

import os
import time
import uuid

from distributed_fs import config
from distributed_fs.errors import FSError
from distributed_fs.file_lock import FileLock


class SessionManager:
    LOCK_NAME = "sessions"

    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    def _load(self):
        data = config.read_json(config.SESSIONS_FILE, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    def _save(self, sessions):
        config.write_json(config.SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _pid_alive(pid):
        if not isinstance(pid, int):
            return False
        if os.name == "nt":
            # Signal probing is unsafe on Windows; assume alive.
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

    def _prune(self, sessions):
        me = os.getpid()
        for client_id in list(sessions):
            info = sessions[client_id]
            pid = info.get("pid") if isinstance(info, dict) else None
            if pid != me and not self._pid_alive(pid):
                del sessions[client_id]

    def create(self, username):
        """Allocate a client slot and return (client_id, session_id)."""
        with FileLock(self.LOCK_NAME, wait=5.0,
                      busy_message="Session store is busy. Please retry later."):
            sessions = self._load()
            self._prune(sessions)
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            client_id = None
            for index in range(1, self.max_clients + 1):
                candidate = f"client{index}"
                if candidate not in sessions:
                    client_id = candidate
                    break
            if client_id is None:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[client_id] = {
                "session_id": session_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": config.now_text(),
            }
            self._save(sessions)
        return client_id, session_id

    def get(self, session_id):
        for client_id, info in self._load().items():
            if isinstance(info, dict) and info.get("session_id") == session_id:
                result = dict(info)
                result["client_id"] = client_id
                return result
        return None

    def remove(self, session_id):
        with FileLock(self.LOCK_NAME, wait=5.0,
                      busy_message="Session store is busy. Please retry later."):
            sessions = self._load()
            for client_id in list(sessions):
                info = sessions[client_id]
                if isinstance(info, dict) and info.get("session_id") == session_id:
                    del sessions[client_id]
            self._save(sessions)

    def active(self):
        result = []
        for client_id, info in sorted(self._load().items()):
            if isinstance(info, dict):
                result.append({
                    "client_id": client_id,
                    "username": info.get("username", "-"),
                    "status": info.get("status", "online"),
                })
        return result
