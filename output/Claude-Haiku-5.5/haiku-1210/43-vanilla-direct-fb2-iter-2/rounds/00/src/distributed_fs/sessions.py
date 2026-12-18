"""Shared session registry (temp/sessions.json) used to limit concurrent clients."""
import os
import time

from distributed_fs.config import SESSIONS_FILE, read_json, write_json_atomic
from distributed_fs.errors import MaxClientsError
from distributed_fs.locking import FileLock

SESSIONS_RESOURCE = "sessions"


def process_alive(pid):
    """Return True if a process with ``pid`` appears to be running."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        process_query_limited_information = 0x1000
        handle = ctypes.windll.kernel32.OpenProcess(process_query_limited_information, False, pid)
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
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
    """Session records: session_id -> {pid, username, status, connected_at}."""

    def __init__(self, max_clients, timeout=30.0):
        self.max_clients = int(max_clients)
        self.timeout = float(timeout)

    @staticmethod
    def _load_alive():
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        if not isinstance(sessions, dict):
            return {}
        return {
            sid: info
            for sid, info in sessions.items()
            if isinstance(info, dict) and process_alive(info.get("pid"))
        }

    def _modify(self, operation):
        with FileLock(SESSIONS_RESOURCE, timeout=self.timeout):
            sessions = self._load_alive()
            result = operation(sessions)
            write_json_atomic(SESSIONS_FILE, {"sessions": sessions})
            return result

    def _new_record(self, pid):
        return {"pid": pid, "username": None, "status": "offline", "connected_at": time.time()}

    def register(self, session_id, pid):
        """Register a client session, failing when the client limit is reached."""

        def operation(sessions):
            if session_id in sessions:
                return sessions[session_id]
            if len(sessions) >= self.max_clients:
                raise MaxClientsError("Maximum number of clients reached.")
            sessions[session_id] = self._new_record(pid)
            return sessions[session_id]

        return self._modify(operation)

    def set_login(self, session_id, username):
        def operation(sessions):
            if session_id not in sessions:
                if len(sessions) >= self.max_clients:
                    raise MaxClientsError("Maximum number of clients reached.")
                sessions[session_id] = self._new_record(os.getpid())
            sessions[session_id].update(username=username, status="online")

        self._modify(operation)

    def set_logout(self, session_id):
        def operation(sessions):
            if session_id in sessions:
                sessions[session_id].update(username=None, status="offline")

        self._modify(operation)

    def remove(self, session_id):
        def operation(sessions):
            sessions.pop(session_id, None)

        self._modify(operation)

    def get(self, session_id):
        return self._load_alive().get(session_id)

    def list_sessions(self):
        sessions = self._load_alive()
        result = []
        for sid, info in sessions.items():
            entry = {"session_id": sid}
            entry.update(info)
            result.append(entry)
        result.sort(key=lambda item: (item.get("connected_at", 0), item["session_id"]))
        return result
