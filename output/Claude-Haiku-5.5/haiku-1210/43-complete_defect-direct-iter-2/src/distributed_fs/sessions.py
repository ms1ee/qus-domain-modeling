"""Shared session table (temp/sessions.json) guarded by a file lock."""
import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.errors import MaxClientsError
from distributed_fs.fileutil import read_json, write_json_atomic
from distributed_fs.locks import FileLock


def _pid_alive(pid):
    if not isinstance(pid, int):
        return False
    if pid == os.getpid() or os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


class SessionManager:
    def __init__(self, max_clients, timeout=30.0):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)
        self.path = paths.SESSIONS_FILE

    def _lock(self):
        return FileLock("sessions", timeout=self.timeout, wait=5.0)

    def _load(self):
        data = read_json(self.path, {"sessions": {}})
        sessions = data.get("sessions")
        return dict(sessions) if isinstance(sessions, dict) else {}

    def _save(self, sessions):
        write_json_atomic(self.path, {"sessions": sessions})

    def create(self, username, client_id):
        with self._lock():
            sessions = self._load()
            for record in sessions.values():
                if record.get("status") == "online" and not _pid_alive(record.get("pid")):
                    record["status"] = "offline"
            active = [r for r in sessions.values() if r.get("status") == "online"]
            if len(active) >= self.max_clients:
                raise MaxClientsError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "pid": os.getpid(),
                "username": username,
                "status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            self._save(sessions)
            return session_id

    def get(self, session_id):
        return self._load().get(session_id)

    def end(self, session_id):
        with self._lock():
            sessions = self._load()
            if session_id in sessions:
                sessions[session_id]["status"] = "offline"
                sessions[session_id]["logout_time"] = time.strftime("%Y-%m-%d %H:%M:%S")
                self._save(sessions)

    def active(self):
        return [
            r for r in self._load().values()
            if r.get("status") == "online" and _pid_alive(r.get("pid"))
        ]
