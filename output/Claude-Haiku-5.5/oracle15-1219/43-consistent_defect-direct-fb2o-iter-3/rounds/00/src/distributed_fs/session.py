"""Shared session registry stored in temp/sessions.json."""

import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.errors import FSError
from distributed_fs.filelock import locked
from distributed_fs.util import load_json, save_json


def _pid_alive(pid):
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


class SessionStore:
    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    def _load(self):
        return load_json(paths.SESSIONS_FILE, {})

    def _save(self, data):
        save_json(paths.SESSIONS_FILE, data)

    @staticmethod
    def _prune(data):
        """Drop sessions whose owning process no longer exists."""
        return {
            sid: info
            for sid, info in data.items()
            if _pid_alive(info.get("pid", 0))
        }

    def register(self, username, client_id):
        """Create a new session. Raises FSError when the client limit is reached."""
        with locked(paths.SESSIONS_LOCK):
            data = self._prune(self._load())
            if len(data) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            data[session_id] = {
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.time(),
            }
            self._save(data)
            return session_id

    def remove(self, session_id):
        with locked(paths.SESSIONS_LOCK):
            data = self._prune(self._load())
            data.pop(session_id, None)
            self._save(data)

    def get(self, session_id):
        if not session_id:
            return None
        return self._prune(self._load()).get(session_id)

    def active(self):
        return self._prune(self._load())
