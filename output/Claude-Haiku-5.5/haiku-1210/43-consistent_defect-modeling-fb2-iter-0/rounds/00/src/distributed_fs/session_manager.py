"""Shared session state stored in temp/sessions.json."""
import os
import uuid
from datetime import datetime

from distributed_fs.errors import FSError, MaxClientsError
from distributed_fs.file_lock import STATE_LOCK_WAIT_SECONDS, state_lock
from distributed_fs.json_store import read_json, write_json_atomic
from distributed_fs.paths import TEMP_DIR

SESSIONS_FILE = os.path.join(TEMP_DIR, "sessions.json")
ONLINE = "online"


def _pid_alive(pid):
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
    def __init__(self, max_clients, timeout):
        self.max_clients = int(max_clients)
        self.timeout = timeout

    def _read(self):
        data = read_json(SESSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def _active(self, sessions):
        return {
            sid: rec for sid, rec in sessions.items()
            if isinstance(rec, dict)
            and rec.get("login_status") == ONLINE
            and _pid_alive(rec.get("pid"))
        }

    def get(self, session_id):
        return self._active(self._read()).get(session_id)

    def count_active(self):
        return len(self._active(self._read()))

    def create_session(self, username, client_id):
        lock = state_lock(self.timeout)
        if not lock.acquire(wait_seconds=STATE_LOCK_WAIT_SECONDS):
            raise FSError("System is busy, please retry later.")
        try:
            active = self._active(self._read())
            if len(active) >= self.max_clients:
                raise MaxClientsError()
            session_id = uuid.uuid4().hex
            active[session_id] = {
                "username": username,
                "client_id": client_id,
                "pid": os.getpid(),
                "login_status": ONLINE,
                "login_time": datetime.now().isoformat(timespec="seconds"),
            }
            write_json_atomic(SESSIONS_FILE, active)
            return session_id
        finally:
            lock.release()

    def remove_session(self, session_id):
        lock = state_lock(self.timeout)
        if not lock.acquire(wait_seconds=STATE_LOCK_WAIT_SECONDS):
            raise FSError("System is busy, please retry later.")
        try:
            active = self._active(self._read())
            active.pop(session_id, None)
            write_json_atomic(SESSIONS_FILE, active)
        finally:
            lock.release()
