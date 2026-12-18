"""Shared session table (temp/sessions.json) used to track active clients."""
import os
import time
import uuid

from distributed_fs import config

LOCK_NAME = "sessions"


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        return True  # liveness is not checked on Windows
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
        self.max_clients = int(max_clients)

    @staticmethod
    def _prune(data):
        for sid in list(data):
            info = data[sid]
            if not isinstance(info, dict) or not _pid_alive(info.get("pid")):
                del data[sid]

    def create(self, client_id, username):
        """Create a session. Returns the session id, or None when the client limit is reached."""

        def mutator(data):
            self._prune(data)
            if len(data) >= self.max_clients:
                return None
            session_id = uuid.uuid4().hex
            data[session_id] = {
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            return session_id

        return config.update_json(config.SESSIONS_FILE, mutator, default={}, lock_name=LOCK_NAME)

    def get(self, session_id):
        if not session_id:
            return None
        data = config.load_json(config.SESSIONS_FILE, {})
        info = data.get(session_id)
        if not isinstance(info, dict) or not _pid_alive(info.get("pid")):
            return None
        result = dict(info)
        result["session_id"] = session_id
        return result

    def remove(self, session_id):
        def mutator(data):
            data.pop(session_id, None)

        config.update_json(config.SESSIONS_FILE, mutator, default={}, lock_name=LOCK_NAME)

    def list_active(self):
        def mutator(data):
            self._prune(data)
            rows = []
            for sid, info in sorted(data.items(), key=lambda kv: kv[1].get("login_time", "")):
                row = dict(info)
                row["session_id"] = sid
                rows.append(row)
            return rows

        return config.update_json(config.SESSIONS_FILE, mutator, default={}, lock_name=LOCK_NAME)
