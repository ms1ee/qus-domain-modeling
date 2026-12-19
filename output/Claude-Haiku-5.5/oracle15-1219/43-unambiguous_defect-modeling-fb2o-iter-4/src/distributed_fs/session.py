"""Shared session store (temp/sessions.json) used by all client processes."""
import contextlib
import os
import sys
import time
import uuid

from distributed_fs import locks, paths, settings
from distributed_fs.errors import ProxyError


def process_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if sys.platform == "win32":
        return True  # signal 0 is not a safe probe on Windows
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
    def __init__(self, timeout_seconds):
        self.timeout_seconds = timeout_seconds

    @contextlib.contextmanager
    def _locked(self):
        try:
            with locks.hold("sessions", self.timeout_seconds, wait=True):
                yield
        except locks.LockBusyError:
            raise ProxyError("System busy, please retry later.", 503)

    @staticmethod
    def _live(sessions):
        if not isinstance(sessions, dict):
            return {}
        return {
            sid: info
            for sid, info in sessions.items()
            if isinstance(info, dict)
            and info.get("login_status") == "online"
            and process_alive(info.get("pid"))
        }

    def login(self, username, client_id, pid, max_clients):
        """Register a session. Returns session_id, or None if the client limit is reached."""
        with self._locked():
            sessions = self._live(settings.read_json(paths.SESSIONS_FILE, {}))
            if len(sessions) >= max_clients:
                settings.write_json(paths.SESSIONS_FILE, sessions)
                return None
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "pid": pid,
            }
            settings.write_json(paths.SESSIONS_FILE, sessions)
            return session_id

    def get(self, session_id):
        if not session_id:
            return None
        sessions = self._live(settings.read_json(paths.SESSIONS_FILE, {}))
        return sessions.get(session_id)

    def remove(self, session_id):
        with self._locked():
            sessions = self._live(settings.read_json(paths.SESSIONS_FILE, {}))
            sessions.pop(session_id, None)
            settings.write_json(paths.SESSIONS_FILE, sessions)

    def list_active(self):
        with self._locked():
            sessions = self._live(settings.read_json(paths.SESSIONS_FILE, {}))
            settings.write_json(paths.SESSIONS_FILE, sessions)
        return sorted(sessions.values(), key=lambda item: item["login_time"])
