"""Shared session table stored in temp/sessions.json, guarded by a file lock."""
import os
import time
import uuid

from distributed_fs import settings
from distributed_fs.errors import FSError
from distributed_fs.file_lock import FileLock


def _pid_alive(pid):
    if pid <= 0 or os.name != "posix":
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
    def __init__(self, max_clients, timeout=60.0):
        self.max_clients = int(max_clients)
        self._timeout = float(timeout)
        self._lock_path = os.path.join(settings.TEMP_DIR, "sessions.lock")

    def _load(self):
        data = settings.load_json(settings.SESSIONS_FILE, {"sessions": {}})
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
            data = {"sessions": {}}
        return data

    def _save(self, data):
        settings.save_json(settings.SESSIONS_FILE, data)

    def _locked(self, func):
        lock = FileLock(self._lock_path, self._timeout)
        if not lock.acquire(wait=self._timeout):
            raise FSError("System is busy. Please retry later.")
        try:
            return func()
        finally:
            lock.release()

    @staticmethod
    def _prune(data):
        sessions = data["sessions"]
        for sid in list(sessions):
            try:
                pid = int(sessions[sid].get("pid", 0))
            except (TypeError, ValueError):
                pid = 0
            if not _pid_alive(pid):
                del sessions[sid]

    def register(self, username, client_id):
        """Create a session. Raises FSError when the client limit is reached."""
        def op():
            data = self._load()
            self._prune(data)
            if len(data["sessions"]) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            data["sessions"][session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.time(),
            }
            self._save(data)
            return session_id

        return self._locked(op)

    def unregister(self, session_id):
        def op():
            data = self._load()
            data["sessions"].pop(session_id, None)
            self._prune(data)
            self._save(data)

        self._locked(op)

    def get(self, session_id):
        def op():
            data = self._load()
            self._prune(data)
            return data["sessions"].get(session_id)

        return self._locked(op)

    def count_active(self):
        def op():
            data = self._load()
            self._prune(data)
            return len(data["sessions"])

        return self._locked(op)
