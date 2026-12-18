"""Shared session table (temp/sessions.json) used by all client processes."""
import os
import time
import uuid

from distributed_fs.errors import DFSError
from distributed_fs.locking import FileLock
from distributed_fs.paths import SESSIONS_FILE
from distributed_fs.settings import read_json, write_json_atomic


class SessionStore:
    """Tracks logged-in clients and assigns unique client IDs (1..max)."""

    def __init__(self, max_clients, timeout):
        self.max_clients = int(max_clients)
        self._lock = FileLock("sessions", timeout)

    @staticmethod
    def _pid_alive(pid):
        if os.name == "nt":
            # Liveness checks by PID are not reliable without extra APIs on Windows.
            return True
        try:
            os.kill(int(pid), 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except (OSError, ValueError, TypeError):
            return False
        return True

    def _load(self):
        data = read_json(SESSIONS_FILE, [])
        if not isinstance(data, list):
            return []
        return [r for r in data if isinstance(r, dict)]

    def _active(self, records):
        return [r for r in records if self._pid_alive(r.get("pid"))]

    def _save(self, records):
        write_json_atomic(SESSIONS_FILE, records)

    def add(self, username):
        """Create a session for username, or raise if the client limit is reached."""
        if not self._lock.acquire(wait=5.0):
            raise DFSError("System is busy, please retry later.")
        try:
            records = self._active(self._load())
            if len(records) >= self.max_clients:
                raise DFSError("Maximum number of clients reached.")
            used = {r.get("client_id") for r in records}
            client_id = next(
                (i for i in range(1, self.max_clients + 1) if i not in used), None
            )
            if client_id is None:
                raise DFSError("Maximum number of clients reached.")
            record = {
                "session_id": uuid.uuid4().hex,
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.time(),
            }
            records.append(record)
            self._save(records)
            return dict(record)
        finally:
            self._lock.release()

    def remove(self, session_id):
        """Remove a session record."""
        if not self._lock.acquire(wait=5.0):
            raise DFSError("System is busy, please retry later.")
        try:
            records = [
                r for r in self._active(self._load())
                if r.get("session_id") != session_id
            ]
            self._save(records)
        finally:
            self._lock.release()

    def get(self, session_id):
        """Return the active session with this ID, or None."""
        if not session_id:
            return None
        for record in self._active(self._load()):
            if record.get("session_id") == session_id:
                return dict(record)
        return None

    def active(self):
        """Return copies of all active session records."""
        return [dict(r) for r in self._active(self._load())]
