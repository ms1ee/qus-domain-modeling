"""Shared session store (temp/sessions.json) used across processes."""
import datetime
import os
import uuid

from distributed_fs.config import load_json, save_json
from distributed_fs.errors import FSError
from distributed_fs.locking import ResourceLock
from distributed_fs.paths import SESSIONS_FILE


def _pid_alive(pid):
    if not isinstance(pid, int):
        return False
    if pid == os.getpid():
        return True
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
    def __init__(self, max_clients, timeout_seconds=30):
        self.max_clients = int(max_clients)
        self.timeout_seconds = timeout_seconds

    def _load(self):
        data = load_json(SESSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _prune(data):
        """Drop sessions whose owning process no longer exists."""
        for session_id in [sid for sid, rec in data.items()
                           if not _pid_alive(rec.get("pid"))]:
            del data[session_id]
        return data

    def _locked(self, action):
        lock = ResourceLock("sessions", "system", self.timeout_seconds)
        if not lock.acquire(wait_seconds=5.0):
            raise FSError("Session store is busy, please retry later.")
        try:
            data = self._prune(self._load())
            result = action(data)
            save_json(SESSIONS_FILE, data)
            return result
        finally:
            lock.release()

    def register(self, record):
        def _add(data):
            if len(data) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            record["loginStatus"] = "online"
            record.setdefault("loginTime", datetime.datetime.now().isoformat(timespec="seconds"))
            data[session_id] = record
            return session_id
        return self._locked(_add)

    def remove(self, session_id):
        def _remove(data):
            data.pop(session_id, None)
        self._locked(_remove)

    def get(self, session_id):
        if not session_id:
            return None
        record = self._load().get(session_id)
        return record if isinstance(record, dict) else None

    def online(self):
        return self._locked(lambda data: dict(data))
