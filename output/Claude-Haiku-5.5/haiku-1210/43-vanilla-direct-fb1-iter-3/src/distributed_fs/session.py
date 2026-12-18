"""Shared session table (temp/sessions.json) for connected clients."""

import os
import time

from distributed_fs.config import read_json, write_json
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock
from distributed_fs.paths import SESSIONS_FILE


class SessionManager:
    """Tracks online clients across processes using a shared JSON file."""

    def __init__(self, max_clients, lock_timeout=30):
        self.max_clients = int(max_clients)
        self.lock_timeout = float(lock_timeout)

    def _lock(self):
        return FileLock("sessions", timeout=5.0, stale_after=self.lock_timeout)

    @staticmethod
    def _pid_alive(pid):
        if not isinstance(pid, int) or pid <= 0:
            return False
        if os.name != "posix":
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

    def _load_live(self):
        data = read_json(SESSIONS_FILE, {})
        if not isinstance(data, dict):
            return {}
        return {
            sid: entry
            for sid, entry in data.items()
            if isinstance(entry, dict) and self._pid_alive(entry.get("pid"))
        }

    def login(self, session_id, username):
        with self._lock():
            sessions = self._load_live()
            if session_id not in sessions and len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            sessions[session_id] = {
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.time(),
            }
            write_json(SESSIONS_FILE, sessions)

    def logout(self, session_id):
        with self._lock():
            sessions = self._load_live()
            entry = sessions.pop(session_id, None)
            write_json(SESSIONS_FILE, sessions)
        return entry.get("username") if entry else None

    def get(self, session_id):
        return self._load_live().get(session_id)

    def active(self):
        return self._load_live()
