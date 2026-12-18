"""Shared session registry (temp/sessions.json) for all client processes."""
import os
import time
import uuid

from distributed_fs.config import read_json, update_json
from distributed_fs.errors import DFSError
from distributed_fs.paths import SESSIONS_FILE, SESSIONS_LOCK_FILE


def pid_alive(pid):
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
    def _prune(sessions):
        for sid in list(sessions.keys()):
            session = sessions[sid]
            if not isinstance(session, dict):
                del sessions[sid]
                continue
            if session.get("login_status") != "online" or not pid_alive(session.get("pid")):
                del sessions[sid]

    def active_sessions(self):
        def mutator(sessions):
            self._prune(sessions)
            return {sid: dict(s) for sid, s in sessions.items()}

        return update_json(SESSIONS_FILE, SESSIONS_LOCK_FILE, {}, mutator)

    def login(self, username, client_id, pid):
        def mutator(sessions):
            self._prune(sessions)
            if len(sessions) >= self.max_clients:
                raise DFSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "pid": pid,
            }
            return session_id

        return update_json(SESSIONS_FILE, SESSIONS_LOCK_FILE, {}, mutator)

    def get(self, session_id):
        if not session_id:
            raise DFSError("Not logged in. Please login first.")
        sessions = read_json(SESSIONS_FILE, {})
        session = sessions.get(session_id) if isinstance(sessions, dict) else None
        if not isinstance(session, dict) or session.get("login_status") != "online":
            raise DFSError("Not logged in. Please login first.")
        return session

    def logout(self, session_id):
        def mutator(sessions):
            sessions.pop(session_id, None)

        update_json(SESSIONS_FILE, SESSIONS_LOCK_FILE, {}, mutator)
