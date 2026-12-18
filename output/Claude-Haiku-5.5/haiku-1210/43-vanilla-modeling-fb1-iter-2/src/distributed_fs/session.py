"""Shared session registry stored in temp/sessions.json."""
import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.errors import DFSError
from distributed_fs.jsonstore import read_json, write_json_atomic
from distributed_fs.locking import ResourceLock


class SessionManager:
    def __init__(self, max_clients, timeout=30):
        self.max_clients = max_clients
        self.timeout = timeout

    def _lock(self):
        return ResourceLock("sessions", self.timeout)

    @staticmethod
    def _load_sessions():
        data = read_json(paths.SESSIONS_FILE, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    @staticmethod
    def _save_sessions(sessions):
        write_json_atomic(paths.SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _pid_alive(pid):
        if not isinstance(pid, int) or pid <= 0:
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

    def _prune(self, sessions):
        return {
            sid: entry for sid, entry in sessions.items()
            if isinstance(entry, dict) and self._pid_alive(entry.get("pid"))
        }

    def active_sessions(self):
        """Return online sessions, removing entries whose client process has exited."""
        with self._lock():
            sessions = self._load_sessions()
            pruned = self._prune(sessions)
            if len(pruned) != len(sessions):
                self._save_sessions(pruned)
            return pruned

    def login(self, username, password, users, client_id, pid):
        if username not in users:
            raise DFSError("Login failed: invalid username.")
        if users[username] != password:
            raise DFSError("Login failed: invalid password.")
        with self._lock():
            sessions = self._prune(self._load_sessions())
            if len(sessions) >= self.max_clients:
                raise DFSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "username": username,
                "login_status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "client_id": client_id,
                "pid": pid,
            }
            self._save_sessions(sessions)
        return session_id

    def get(self, session_id):
        entry = self._load_sessions().get(session_id)
        if not isinstance(entry, dict):
            raise DFSError("Session is not active. Please login first.")
        return entry

    def logout(self, session_id):
        with self._lock():
            sessions = self._load_sessions()
            sessions.pop(session_id, None)
            self._save_sessions(sessions)
