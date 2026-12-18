"""Shared session registry (temp/sessions.json) limiting concurrent clients."""

import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.errors import LockBusyError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonio import read_json, write_json

SESSIONS_LOCK = os.path.join(paths.TEMP_DIR, "sessions.lock")


def process_alive(pid):
    """Check whether a process is still running (POSIX; assumed alive on Windows)."""
    if pid is None:
        return False
    if os.name == "nt":
        return True
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (OSError, ValueError):
        return False
    return True


class SessionManager:
    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    def _load_live(self):
        data = read_json(paths.SESSIONS_FILE, {"sessions": {}})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return {
            sid: info
            for sid, info in sessions.items()
            if isinstance(info, dict) and process_alive(info.get("pid"))
        }

    def active_sessions(self):
        return self._load_live()

    def register(self, username):
        """Register a new session. Returns (session_id, None) or (None, error message)."""
        try:
            with FileLock(SESSIONS_LOCK, exclusive=True, wait=5.0):
                live = self._load_live()
                if len(live) >= self.max_clients:
                    return None, "Maximum number of clients reached."
                session_id = "%s-%d-%s" % (username, os.getpid(), uuid.uuid4().hex[:8])
                live[session_id] = {
                    "username": username,
                    "pid": os.getpid(),
                    "status": "online",
                    "login_time": time.time(),
                }
                write_json(paths.SESSIONS_FILE, {"sessions": live})
                return session_id, None
        except LockBusyError:
            return None, "System is busy, please retry later."

    def unregister(self, session_id):
        with FileLock(SESSIONS_LOCK, exclusive=True, wait=5.0):
            live = self._load_live()
            live.pop(session_id, None)
            write_json(paths.SESSIONS_FILE, {"sessions": live})
