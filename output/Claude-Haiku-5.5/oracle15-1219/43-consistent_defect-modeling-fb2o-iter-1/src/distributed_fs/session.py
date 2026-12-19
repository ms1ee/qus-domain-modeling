"""Shared session store (temp/sessions.json) enforcing the maximum number of clients."""

import os
import time
import uuid

from distributed_fs.config import LOCK_WAIT_SECONDS, SESSIONS_FILE, TEMP_DIR
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonio import read_json, write_json


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        # Signal probing is unsafe on Windows; treat sessions as alive.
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
    """Login sessions shared by all client processes."""

    def __init__(self, max_clients):
        self.max_clients = max_clients
        self._lock = FileLock(os.path.join(TEMP_DIR, "sessions.lock"))

    @staticmethod
    def _read():
        data = read_json(SESSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _prune(data):
        dead = [sid for sid, info in data.items()
                if not isinstance(info, dict) or not _pid_alive(info.get("pid"))]
        for sid in dead:
            del data[sid]

    def _locked(self, mutator):
        if not self._lock.acquire(wait=LOCK_WAIT_SECONDS):
            raise FSError("Session store is busy. Please retry later.")
        try:
            data = self._read()
            self._prune(data)
            result = mutator(data)
            write_json(SESSIONS_FILE, data)
            return result
        finally:
            self._lock.release()

    def create(self, username, client_id):
        def mutator(data):
            if len(data) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            data[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "pid": os.getpid(),
            }
            return session_id

        return self._locked(mutator)

    def get(self, session_id):
        info = self._read().get(session_id)
        if not isinstance(info, dict) or not _pid_alive(info.get("pid")):
            return None
        return info

    def remove(self, session_id):
        def mutator(data):
            data.pop(session_id, None)

        self._locked(mutator)

    def active(self):
        return self._locked(lambda data: [dict(info) for info in data.values()])
