"""Shared session management stored in temp/sessions.json."""
import os
import time
import uuid

from .config import SESSIONS_FILE, FSError, read_json, write_json
from .locks import FileLock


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
        self.timeout = float(timeout)
        # Sessions created through this manager (possibly in this process).
        self._own_sessions = set()

    def _lock(self):
        return FileLock("sessions", timeout=self.timeout)

    def _live(self, sessions):
        live = {}
        for sid, info in sessions.items():
            if info.get("status") != "online":
                continue
            pid = info.get("pid")
            if pid == os.getpid() and sid not in self._own_sessions:
                # Stale session left by a different manager in this process.
                continue
            if not _pid_alive(pid):
                continue
            live[sid] = info
        return live

    def login(self, username):
        """Create a session. Returns (session_id, client_id)."""
        with self._lock():
            sessions = self._live(read_json(SESSIONS_FILE, {}))
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            used = {info["client_id"] for info in sessions.values()}
            client_id = next(i for i in range(1, self.max_clients + 1)
                             if i not in used)
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.time(),
            }
            write_json(SESSIONS_FILE, sessions)
            self._own_sessions.add(session_id)
            return session_id, client_id

    def logout(self, session_id):
        with self._lock():
            sessions = read_json(SESSIONS_FILE, {})
            info = sessions.pop(session_id, None)
            self._own_sessions.discard(session_id)
            if info is not None:
                write_json(SESSIONS_FILE, self._live(sessions))
            return info

    def get(self, session_id):
        sessions = self._live(read_json(SESSIONS_FILE, {}))
        info = sessions.get(session_id)
        if info is None:
            return None
        return dict(info)

    def active(self):
        sessions = self._live(read_json(SESSIONS_FILE, {}))
        return sorted((dict(info) for info in sessions.values()),
                      key=lambda i: i["client_id"])
