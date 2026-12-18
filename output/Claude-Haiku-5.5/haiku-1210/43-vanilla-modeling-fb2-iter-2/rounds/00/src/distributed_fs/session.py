"""Shared session store (temp/sessions.json) used to track active clients."""
import datetime
import os
import uuid

from distributed_fs.errors import FSError
from distributed_fs.fileutil import read_json, write_json
from distributed_fs.locking import FileLock
from distributed_fs.paths import SESSIONS_FILE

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
    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    @staticmethod
    def _lock():
        return FileLock(
            "sessions",
            owner="session-manager",
            timeout=5.0,
            stale_after=30.0,
            busy_message="Session store is busy, please retry later.",
        )

    @staticmethod
    def _load():
        data = read_json(SESSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _prune(data):
        return {
            sid: session
            for sid, session in data.items()
            if isinstance(session, dict)
            and session.get("login_status") == ONLINE
            and _pid_alive(session.get("pid"))
        }

    def login(self, username, client_id, pid):
        with self._lock():
            data = self._prune(self._load())
            for session in data.values():
                if session.get("username") == username:
                    raise FSError("This user is already logged in.")
            if len(data) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            data[session_id] = {
                "session_id": session_id,
                "username": username,
                "client_id": client_id,
                "pid": pid,
                "login_status": ONLINE,
                "login_time": datetime.datetime.now().isoformat(timespec="seconds"),
            }
            write_json(SESSIONS_FILE, data)
        return session_id

    def logout(self, session_id):
        with self._lock():
            data = self._prune(self._load())
            data.pop(session_id, None)
            write_json(SESSIONS_FILE, data)

    def get(self, session_id):
        if not session_id:
            return None
        session = self._load().get(session_id)
        if isinstance(session, dict) and session.get("login_status") == ONLINE:
            return session
        return None

    def list_online(self):
        sessions = list(self._prune(self._load()).values())
        sessions.sort(key=lambda s: s.get("login_time", ""))
        return sessions
