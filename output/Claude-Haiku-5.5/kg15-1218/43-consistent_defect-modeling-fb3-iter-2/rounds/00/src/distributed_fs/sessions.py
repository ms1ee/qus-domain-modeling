"""Shared session table stored as JSON in temp/sessions.json."""

import datetime
import os
import uuid

from distributed_fs import config
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock


def pid_alive(pid):
    """Return True if a process with ``pid`` appears to be running."""
    if not isinstance(pid, int) or pid <= 0:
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


class SessionStore(object):
    """Tracks active client sessions shared by all client processes."""

    def __init__(self, max_clients=config.MAX_CLIENTS, path=None):
        self.max_clients = int(max_clients)
        self.path = path or config.SESSIONS_FILE

    def _load(self):
        data = config.read_json(self.path, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    def _save(self, sessions):
        config.write_json(self.path, {"sessions": sessions})

    @staticmethod
    def _prune(sessions):
        """Drop sessions whose owning process no longer exists."""
        return {sid: s for sid, s in sessions.items()
                if isinstance(s, dict) and pid_alive(s.get("pid"))}

    def add(self, username, client_id):
        """Create a session; raises FSError when the client limit is reached."""
        with FileLock("sessions", wait=5.0):
            sessions = self._prune(self._load())
            if len(sessions) >= self.max_clients:
                self._save(sessions)
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "pid": os.getpid(),
                "login_time": datetime.datetime.now().isoformat(timespec="seconds"),
            }
            self._save(sessions)
            return session_id

    def get(self, session_id):
        session = self._load().get(session_id)
        return session if isinstance(session, dict) else None

    def remove(self, session_id):
        with FileLock("sessions", wait=5.0):
            sessions = self._prune(self._load())
            sessions.pop(session_id, None)
            self._save(sessions)

    def active(self):
        return list(self._prune(self._load()).values())
