"""Shared session store (temp/sessions.json) used to track active clients."""
import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.config_manager import read_json, write_json
from distributed_fs.errors import DFSError
from distributed_fs.locking import resource_lock

SESSION_LOCK = "sessions"
_BUSY_MESSAGE = "Session store is busy. Please retry later."


def pid_alive(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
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


def _active_only(sessions):
    return {
        sid: s for sid, s in sessions.items()
        if isinstance(s, dict) and s.get("status") == "online" and pid_alive(s.get("pid"))
    }


class SessionManager:
    def _load(self):
        data = read_json(paths.SESSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def list_active(self):
        return list(_active_only(self._load()).values())

    def get(self, session_id):
        if not session_id:
            return None
        return _active_only(self._load()).get(session_id)

    def create(self, username, client_id, max_clients):
        with resource_lock(SESSION_LOCK, wait=5.0, busy_message=_BUSY_MESSAGE):
            sessions = _active_only(self._load())
            if len(sessions) >= int(max_clients):
                raise DFSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": str(client_id),
                "pid": os.getpid(),
                "username": username,
                "status": "online",
                "login_time": time.time(),
            }
            write_json(paths.SESSIONS_FILE, sessions)
        return session_id

    def remove(self, session_id):
        with resource_lock(SESSION_LOCK, wait=5.0, busy_message=_BUSY_MESSAGE):
            sessions = self._load()
            sessions.pop(session_id, None)
            write_json(paths.SESSIONS_FILE, _active_only(sessions))
