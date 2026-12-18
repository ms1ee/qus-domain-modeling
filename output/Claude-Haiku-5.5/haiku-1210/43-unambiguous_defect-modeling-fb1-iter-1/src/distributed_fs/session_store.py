"""Shared session file (temp/sessions.json) used by all client processes."""

import os
import uuid
from datetime import datetime

from distributed_fs.errors import CapacityError, FSError
from distributed_fs.json_store import read_json, write_json
from distributed_fs.locking import FileLock
from distributed_fs.paths import SESSIONS_FILE


def _pid_alive(pid):
    if pid is None:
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
    def __init__(self, path=SESSIONS_FILE):
        self.path = path

    def _load(self):
        data = read_json(self.path, {})
        return data if isinstance(data, dict) else {}

    def _acquire(self):
        lock = FileLock("sessions", f"pid-{os.getpid()}", timeout_seconds=10, wait_seconds=10)
        if not lock.acquire():
            raise FSError("Session store is busy. Please retry later.")
        return lock

    @staticmethod
    def _prune(data):
        """Drop sessions whose client process no longer exists."""
        return {
            sid: record
            for sid, record in data.items()
            if isinstance(record, dict) and _pid_alive(record.get("pid"))
        }

    def _update(self, mutate):
        lock = self._acquire()
        try:
            data = self._prune(self._load())
            result = mutate(data)
            write_json(self.path, data)
            return result
        finally:
            lock.release()

    def add(self, username, client_id, pid, cache_dir, max_clients):
        def mutate(data):
            if len(data) >= int(max_clients):
                raise CapacityError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            data[session_id] = {
                "session_id": session_id,
                "client_id": str(client_id),
                "pid": int(pid),
                "username": username,
                "login_status": "online",
                "login_time": datetime.now().isoformat(timespec="seconds"),
                "cache_dir": cache_dir,
            }
            return session_id

        return self._update(mutate)

    def remove(self, session_id):
        def mutate(data):
            data.pop(session_id, None)

        self._update(mutate)

    def active_sessions(self):
        def mutate(data):
            return sorted((dict(record) for record in data.values()), key=lambda r: r.get("login_time", ""))

        return self._update(mutate)

    def get(self, session_id):
        record = self._load().get(session_id)
        if not isinstance(record, dict):
            return None
        if not _pid_alive(record.get("pid")):
            return None
        return dict(record)
