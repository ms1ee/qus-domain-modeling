"""Shared session table stored in temp/sessions.json."""
import os
import uuid
from datetime import datetime

from distributed_fs.config import atomic_write_json, read_json
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.paths import SESSIONS_FILE

ONLINE = "online"
OFFLINE = "offline"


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
    LOCK_NAME = "sessions"

    def __init__(self, max_clients, lock_timeout=30):
        self.max_clients = int(max_clients)
        self.lock_timeout = lock_timeout

    def _load(self):
        return read_json(SESSIONS_FILE, {})

    def _mutate(self, mutate):
        lock = FileLock(self.LOCK_NAME, stale_after=self.lock_timeout)
        if not lock.acquire(wait=5.0):
            raise FSError("System is busy, please retry later.")
        try:
            data = self._load()
            result = mutate(data)
            atomic_write_json(SESSIONS_FILE, data)
            return result
        finally:
            lock.release()

    def open_session(self, username):
        def mutate(data):
            for sid in list(data.keys()):
                entry = data[sid]
                if not isinstance(entry, dict) or not pid_alive(entry.get("pid")):
                    del data[sid]
            active = [e for e in data.values() if e.get("login_status") == ONLINE]
            if len(active) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            pid = os.getpid()
            session_id = uuid.uuid4().hex
            entry = {
                "session_id": session_id,
                "client_id": f"client_{pid}",
                "username": username,
                "login_status": ONLINE,
                "login_time": datetime.now().isoformat(timespec="seconds"),
                "pid": pid,
            }
            data[session_id] = entry
            return dict(entry)

        return self._mutate(mutate)

    def close_session(self, session_id):
        def mutate(data):
            return data.pop(session_id, None)

        return self._mutate(mutate)

    def get_session(self, session_id):
        entry = self._load().get(session_id)
        if not isinstance(entry, dict) or not pid_alive(entry.get("pid")):
            return None
        return dict(entry)

    def active_sessions(self):
        result = []
        for entry in self._load().values():
            if isinstance(entry, dict) and entry.get("login_status") == ONLINE and pid_alive(entry.get("pid")):
                result.append({
                    "client_id": entry.get("client_id"),
                    "username": entry.get("username"),
                    "login_time": entry.get("login_time"),
                })
        return result
