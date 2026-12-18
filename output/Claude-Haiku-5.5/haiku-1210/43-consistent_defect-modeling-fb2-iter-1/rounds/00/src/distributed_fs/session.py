"""Shared session table stored in temp/sessions.json."""

import os
import uuid

from distributed_fs import paths
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.logger import now_iso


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


class SessionManager:
    def __init__(self, max_clients, timeout):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)
        self.lock_path = os.path.join(paths.TEMP_DIR, "sessions.lock")

    def _transaction(self, action):
        lock = FileLock(self.lock_path, "sessions", True, self.timeout)
        lock.acquire(wait=5.0)
        try:
            data = read_json(paths.SESSIONS_FILE, {})
            sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
            if not isinstance(sessions, dict):
                sessions = {}
            dead = [
                sid for sid, info in sessions.items()
                if not _pid_alive(info.get("pid") if isinstance(info, dict) else None)
            ]
            for sid in dead:
                del sessions[sid]
            result = action(sessions)
            write_json(paths.SESSIONS_FILE, {"sessions": sessions})
            return result
        finally:
            lock.release()

    def create(self, client_id, username):
        def action(sessions):
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": now_iso(),
                "pid": os.getpid(),
            }
            return session_id

        return self._transaction(action)

    def get(self, session_id):
        def action(sessions):
            info = sessions.get(session_id)
            return dict(info) if isinstance(info, dict) else None

        return self._transaction(action)

    def remove(self, session_id):
        def action(sessions):
            sessions.pop(session_id, None)

        self._transaction(action)

    def active_count(self):
        return self._transaction(lambda sessions: len(sessions))

    def clear(self):
        def action(sessions):
            sessions.clear()

        self._transaction(action)
