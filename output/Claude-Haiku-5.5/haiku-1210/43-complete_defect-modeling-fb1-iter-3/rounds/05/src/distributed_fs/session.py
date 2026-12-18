"""Shared session store (temp/sessions.json) used by all client processes."""
import os
import uuid

from distributed_fs.common import (
    DEFAULT_OPERATION_TIMEOUT,
    FSError,
    LOCK_WAIT_SECONDS,
    now_iso,
    read_json,
    write_json,
)
from distributed_fs.locks import locked
from distributed_fs.paths import SESSIONS_FILE

SESSION_RESOURCE = "sessions"


def _process_alive(pid):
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


class SessionManager:
    def __init__(self, max_clients, timeout=DEFAULT_OPERATION_TIMEOUT):
        self.max_clients = max_clients
        self.timeout = timeout

    def _lock(self):
        return locked(SESSION_RESOURCE, "Session store is busy, please retry later.",
                      LOCK_WAIT_SECONDS, self.timeout)

    def _load(self):
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    def _save(self, sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    def create(self, username, client_id, cache_dir):
        with self._lock():
            sessions = {
                sid: record for sid, record in self._load().items()
                if isinstance(record, dict) and _process_alive(record.get("pid"))
            }
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "username": username,
                "client_id": client_id,
                "pid": os.getpid(),
                "cache_dir": cache_dir,
                "login_status": "online",
                "login_time": now_iso(),
            }
            self._save(sessions)
            return session_id

    def get(self, session_id):
        if not session_id:
            return None
        record = self._load().get(session_id)
        if not isinstance(record, dict):
            return None
        session = dict(record)
        session["session_id"] = session_id
        return session

    def remove(self, session_id):
        with self._lock():
            sessions = self._load()
            sessions.pop(session_id, None)
            self._save(sessions)

    def list_active(self):
        active = []
        for session_id, record in self._load().items():
            if not isinstance(record, dict) or not _process_alive(record.get("pid")):
                continue
            item = dict(record)
            item["session_id"] = session_id
            active.append(item)
        return sorted(active, key=lambda item: str(item.get("login_time", "")))
