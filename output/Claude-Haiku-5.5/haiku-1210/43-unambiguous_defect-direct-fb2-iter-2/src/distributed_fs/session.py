"""Shared session store (temp/sessions.json) used by all client processes."""
import os
import time

from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import SESSIONS_FILE


def _pid_alive(pid):
    """Best-effort check whether a process is still running."""
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        # Probing with os.kill is unsafe on Windows; rely on explicit logout instead.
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
    """Tracks online clients; enforces the maximum number of clients."""

    def __init__(self, stale_after=30.0):
        self.stale_after = float(stale_after)

    def _lock(self):
        return FileLock("sessions", wait=5.0, stale_after=self.stale_after)

    @staticmethod
    def _load():
        data = read_json(SESSIONS_FILE, {"sessions": {}})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return sessions if isinstance(sessions, dict) else {}

    @staticmethod
    def _save(sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _is_online(record):
        if not isinstance(record, dict) or record.get("status") != "online":
            return False
        return _pid_alive(int(record.get("pid", 0)))

    def login(self, username, max_clients):
        """Register a new online session and return its session id."""
        lock = self._lock()
        if not lock.acquire():
            raise FSError("Session store is busy, please retry later.")
        try:
            sessions = self._load()
            for record in sessions.values():
                if isinstance(record, dict) and record.get("status") == "online":
                    if not _pid_alive(int(record.get("pid", 0))):
                        record["status"] = "offline"
            sessions = {k: v for k, v in sessions.items()
                        if isinstance(v, dict) and v.get("status") == "online"}
            active = [r for r in sessions.values() if self._is_online(r)]
            if len(active) >= int(max_clients):
                raise FSError("Maximum number of clients reached.")
            pid = os.getpid()
            session_id = f"{pid}-{time.time_ns()}"
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": f"client_{pid}",
                "username": username,
                "pid": pid,
                "status": "online",
                "login_time": time.time(),
            }
            self._save(sessions)
            return session_id
        finally:
            lock.release()

    def get(self, session_id):
        """Return a copy of an online session record, or None."""
        if not session_id:
            return None
        record = self._load().get(session_id)
        return dict(record) if self._is_online(record) else None

    def logout(self, session_id):
        """Mark a session offline. Returns True if the session existed."""
        lock = self._lock()
        if not lock.acquire():
            raise FSError("Session store is busy, please retry later.")
        try:
            sessions = self._load()
            record = sessions.get(session_id)
            if not isinstance(record, dict):
                return False
            record["status"] = "offline"
            record["logout_time"] = time.time()
            self._save(sessions)
            return True
        finally:
            lock.release()

    def active_sessions(self):
        """Return copies of all online sessions."""
        return [dict(r) for r in self._load().values() if self._is_online(r)]
