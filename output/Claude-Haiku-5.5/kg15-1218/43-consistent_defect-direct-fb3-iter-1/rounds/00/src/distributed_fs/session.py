"""Shared session table (temp/sessions.json), guarded by a file lock across processes."""
import os
from contextlib import contextmanager

from distributed_fs.filelock import FileLock
from distributed_fs.paths import TEMP_DIR
from distributed_fs.utils import FSError, new_id, now_str, read_json, write_json

SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
SESSIONS_LOCK = os.path.join(TEMP_DIR, "sessions.lock")


def _pid_alive(pid):
    """Best-effort liveness check; on non-POSIX systems sessions are assumed alive."""
    if os.name != "posix" or not pid:
        return True
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except (OSError, ValueError, TypeError):
        return True
    return True


class SessionManager:
    def __init__(self, system_config):
        self.max_clients = int(system_config["max_clients"])
        self.timeout = float(system_config["operation_timeout"])

    @contextmanager
    def _locked(self):
        lock = FileLock(SESSIONS_LOCK, self.timeout)
        if not lock.acquire(wait=5.0):
            raise FSError("System is busy. Please retry later.")
        try:
            yield
        finally:
            lock.release()

    def _load(self):
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return sessions if isinstance(sessions, dict) else {}

    def _save(self, sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _live(sessions):
        """Keep only online sessions whose owning process is still alive."""
        return {
            sid: s
            for sid, s in sessions.items()
            if isinstance(s, dict) and s.get("status") == "online" and _pid_alive(s.get("pid"))
        }

    def create(self, username, client_id):
        with self._locked():
            sessions = self._live(self._load())
            if len(sessions) >= self.max_clients:
                self._save(sessions)
                raise FSError("Maximum number of clients reached.")
            session_id = new_id()
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "pid": os.getpid(),
                "status": "online",
                "login_time": now_str(),
            }
            self._save(sessions)
            return session_id

    def get(self, session_id):
        record = self._load().get(session_id)
        if isinstance(record, dict) and record.get("status") == "online" and _pid_alive(record.get("pid")):
            return dict(record)
        return None

    def remove(self, session_id):
        with self._locked():
            sessions = self._load()
            existed = sessions.pop(session_id, None) is not None
            self._save(sessions)
            return existed

    def list_active(self):
        return [dict(s) for s in self._live(self._load()).values()]
