"""Shared session table (temp/sessions.json) used by all client processes."""
import os
import time
import uuid

from distributed_fs import config, paths
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock


def _pid_alive(pid):
    """Best-effort liveness check. Only reliable on POSIX systems."""
    if pid <= 0:
        return False
    if os.name != "posix":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


class SessionStore:
    def __init__(self, path=paths.SESSIONS_FILE, timeout=30):
        self.path = path
        self.timeout = timeout

    def _transact(self, operation):
        lock = FileLock("sessions", f"session-{os.getpid()}", self.timeout)
        if not lock.acquire(wait=10):
            raise FSError("System busy, please retry later.")
        try:
            data = config.read_json(self.path, {"sessions": {}})
            sessions = data.get("sessions") if isinstance(data, dict) else None
            if not isinstance(sessions, dict):
                sessions = {}
            for session_id in list(sessions):
                pid = int(sessions[session_id].get("pid", 0))
                if not _pid_alive(pid):
                    del sessions[session_id]
            result = operation(sessions)
            config.write_json(self.path, {"sessions": sessions})
            return result
        finally:
            lock.release()

    def create(self, username, client_id, pid, max_clients):
        def operation(sessions):
            if len(sessions) >= max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "pid": pid,
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            return session_id

        return self._transact(operation)

    def get(self, session_id):
        if not session_id:
            return None
        return self._transact(lambda sessions: (
            dict(sessions[session_id]) if session_id in sessions else None
        ))

    def remove(self, session_id):
        """Remove a session; return its username, or None if absent."""
        def operation(sessions):
            entry = sessions.pop(session_id, None)
            return entry["username"] if entry else None

        return self._transact(operation)

    def active(self):
        return self._transact(lambda sessions: sorted(
            (dict(entry) for entry in sessions.values()),
            key=lambda entry: entry["client_id"],
        ))
