"""Shared session table (temp/sessions.json) used to track online clients."""
import os
import time
import uuid

from distributed_fs.common import load_json, now_text, save_json
from distributed_fs.errors import DFSError
from distributed_fs.locking import FileLock
from distributed_fs.paths import SESSIONS_FILE

TABLE_LOCK = "session-table"


def pid_alive(pid):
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


class SessionManager:
    def __init__(self, timeout_seconds=30):
        self.timeout = int(timeout_seconds)

    def _acquire(self):
        lock = FileLock(TABLE_LOCK, self.timeout)
        if not lock.acquire(wait_seconds=5.0):
            raise DFSError("System busy, retry later.")
        return lock

    def _load_live(self):
        table = load_json(SESSIONS_FILE, {})
        if not isinstance(table, dict):
            return {}
        return {
            sid: rec
            for sid, rec in table.items()
            if isinstance(rec, dict) and pid_alive(rec.get("pid"))
        }

    def create(self, username, max_clients):
        """Register a new online session; enforces the maximum client count."""
        lock = self._acquire()
        try:
            table = self._load_live()
            online = [r for r in table.values() if r.get("login_status") == "online"]
            if len(online) >= int(max_clients):
                raise DFSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            pid = os.getpid()
            table[session_id] = {
                "session_id": session_id,
                "client_id": f"client_{pid}",
                "pid": pid,
                "username": username,
                "login_status": "online",
                "login_time": now_text(),
            }
            save_json(SESSIONS_FILE, table)
            return session_id
        finally:
            lock.release()

    def get(self, session_id):
        """Return a copy of an online session record, or None."""
        if not session_id:
            return None
        record = self._load_live().get(session_id)
        if record and record.get("login_status") == "online":
            return dict(record)
        return None

    def remove(self, session_id):
        """Remove a session; returns its record or None."""
        lock = self._acquire()
        try:
            table = self._load_live()
            record = table.pop(session_id, None)
            save_json(SESSIONS_FILE, table)
            return record
        finally:
            lock.release()

    def list_active(self):
        """Return all online sessions ordered by login time."""
        records = [r for r in self._load_live().values() if r.get("login_status") == "online"]
        return sorted((dict(r) for r in records), key=lambda r: r.get("login_time", ""))
