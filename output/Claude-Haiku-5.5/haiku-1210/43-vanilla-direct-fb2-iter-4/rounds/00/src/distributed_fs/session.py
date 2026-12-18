"""Shared session registry (temp/sessions.json) used by all client processes."""

import os
import time
import uuid

from distributed_fs.config import SESSIONS_FILE, lock_path
from distributed_fs.errors import SessionError
from distributed_fs.jsonstore import read_json, update_json


def _pid_alive(pid):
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


def _empty():
    return {"sessions": {}}


class SessionManager:
    """Tracks online sessions and enforces the maximum number of clients."""

    def __init__(self, max_clients):
        self.max_clients = int(max_clients)
        self.path = SESSIONS_FILE
        self.lock_file = lock_path("sessions")

    def _load(self):
        data = read_json(self.path, _empty())
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
            return _empty()
        return data

    @staticmethod
    def _prune(sessions):
        for sid in list(sessions):
            info = sessions[sid]
            if not isinstance(info, dict) or not _pid_alive(info.get("pid")):
                del sessions[sid]

    def create(self, username, client_id, pid):
        def mutator(data):
            sessions = data.setdefault("sessions", {})
            self._prune(sessions)
            if len(sessions) >= self.max_clients:
                return None
            record = {
                "session_id": uuid.uuid4().hex,
                "username": username,
                "client_id": str(client_id),
                "pid": int(pid),
                "status": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            sessions[record["session_id"]] = record
            return dict(record)

        record = update_json(self.path, self.lock_file, _empty(), mutator)
        if record is None:
            raise SessionError("Maximum number of clients reached.")
        return record

    def get(self, session_id):
        if not session_id:
            return None
        record = self._load()["sessions"].get(session_id)
        if not isinstance(record, dict) or not _pid_alive(record.get("pid")):
            return None
        return dict(record)

    def remove(self, session_id):
        def mutator(data):
            sessions = data.setdefault("sessions", {})
            return sessions.pop(session_id, None)

        return update_json(self.path, self.lock_file, _empty(), mutator)

    def active(self):
        def mutator(data):
            sessions = data.setdefault("sessions", {})
            self._prune(sessions)
            return [dict(v) for v in sessions.values()]

        records = update_json(self.path, self.lock_file, _empty(), mutator)
        return sorted(records, key=lambda r: r.get("login_time", ""))
