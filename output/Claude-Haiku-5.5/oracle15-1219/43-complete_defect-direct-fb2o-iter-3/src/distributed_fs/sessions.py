"""Shared session table stored in temp/sessions.json, used by all client processes."""

import os
import time
import uuid

from distributed_fs import fsutil, paths
from distributed_fs.errors import FSError

SESSION_RESOURCE = "sessions"


def _pid_alive(pid):
    """Best-effort check whether a client process is still running."""
    if pid is None:
        return False
    try:
        pid = int(pid)
    except (TypeError, ValueError):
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


class SessionStore:
    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    @staticmethod
    def _prune(sessions):
        for sid in list(sessions):
            info = sessions[sid]
            if info.get("status") != "online" or not _pid_alive(info.get("client_id")):
                del sessions[sid]

    def _update(self, mutate):
        def wrapper(data):
            sessions = data.setdefault("sessions", {})
            self._prune(sessions)
            return mutate(sessions)

        return fsutil.update_json(SESSION_RESOURCE, paths.SESSIONS_FILE,
                                  {"sessions": {}}, wrapper)

    def _read_sessions(self):
        data = fsutil.read_json(paths.SESSIONS_FILE, {"sessions": {}})
        if not isinstance(data, dict):
            return {}
        return data.get("sessions", {})

    def login(self, username, client_id):
        """Create a session. Raises FSError if the client limit is reached."""
        def mutate(sessions):
            online = [s for s in sessions.values() if s.get("status") == "online"]
            if len(online) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "username": username,
                "client_id": client_id,
                "status": "online",
                "login_time": time.time(),
            }
            return session_id

        return self._update(mutate)

    def logout(self, session_id):
        def mutate(sessions):
            info = sessions.get(session_id)
            if info is not None:
                info["status"] = "offline"
            return None

        self._update(mutate)

    def get(self, session_id):
        """Return the online session as a dict, or None."""
        info = self._read_sessions().get(session_id)
        if not info or info.get("status") != "online":
            return None
        if not _pid_alive(info.get("client_id")):
            return None
        return dict(info, session_id=session_id)

    def list_online(self):
        result = []
        for sid, info in self._read_sessions().items():
            if info.get("status") == "online" and _pid_alive(info.get("client_id")):
                result.append(dict(info, session_id=sid))
        return result
