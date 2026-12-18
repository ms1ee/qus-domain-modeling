"""Shared session store (temp/sessions.json) used by all client processes."""
import os
import time
import uuid

from distributed_fs import fsutil, paths
from distributed_fs.errors import DFSError
from distributed_fs.locking import FileLock


def _pid_alive(pid):
    """Best-effort check whether a process is still running."""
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
    """Tracks online client sessions and enforces the maximum client count."""

    RESOURCE = "sessions"

    def __init__(self, max_clients, timeout):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)

    def _load(self):
        data = fsutil.read_json(paths.SESSIONS_FILE, {})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return sessions if isinstance(sessions, dict) else {}

    def _save(self, sessions):
        fsutil.write_json_atomic(paths.SESSIONS_FILE, {"sessions": sessions})

    def _lock(self):
        return FileLock(self.RESOURCE, os.getpid(), timeout=self.timeout)

    def create(self, username):
        """Register a new online session. Returns (session_id, client_id)."""
        lock = self._lock()
        if not lock.acquire(wait=5.0):
            raise DFSError("System is busy, please retry later.", 423)
        try:
            sessions = {
                sid: record
                for sid, record in self._load().items()
                if _pid_alive(record.get("pid"))
            }
            if len(sessions) >= self.max_clients:
                raise DFSError("Maximum number of clients reached.", 503)
            used = {record.get("client_id") for record in sessions.values()}
            client_id = next(
                f"client{i}"
                for i in range(1, self.max_clients + 1)
                if f"client{i}" not in used
            )
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "pid": os.getpid(),
                "login_status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            self._save(sessions)
            return session_id, client_id
        finally:
            lock.release()

    def get(self, session_id):
        """Return the live session record, or None if absent or its process is gone."""
        record = self._load().get(session_id)
        if record is None or not _pid_alive(record.get("pid")):
            return None
        return record

    def remove(self, session_id):
        """Remove a session record."""
        lock = self._lock()
        if not lock.acquire(wait=5.0):
            raise DFSError("System is busy, please retry later.", 423)
        try:
            sessions = self._load()
            sessions.pop(session_id, None)
            self._save(sessions)
        finally:
            lock.release()

    def active(self):
        """List live sessions as dictionaries."""
        result = []
        for sid, record in self._load().items():
            if _pid_alive(record.get("pid")):
                item = dict(record)
                item["session_id"] = sid
                result.append(item)
        return sorted(result, key=lambda item: item.get("client_id", ""))
