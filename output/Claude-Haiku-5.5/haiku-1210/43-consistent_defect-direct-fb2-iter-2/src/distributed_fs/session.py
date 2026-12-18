"""Shared session management (login, logout, client slots) via a JSON file."""
import os
import uuid

from .common import FSError, now_str, read_json, write_json
from .locks import run_locked
from .logger import log_event
from .paths import SESSIONS_FILE, SESSIONS_LOCK
from .settings import load_users


def _pid_alive(pid):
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
    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    @staticmethod
    def _load():
        data = read_json(SESSIONS_FILE, None)
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
            data = {"sessions": {}}
        return data

    @staticmethod
    def _prune(data):
        sessions = data["sessions"]
        for sid in list(sessions):
            info = sessions[sid]
            if not isinstance(info, dict) or not _pid_alive(info.get("pid")):
                del sessions[sid]
        return data

    def login(self, username, password):
        users = load_users()
        record = users.get(username)
        stored = record.get("password") if isinstance(record, dict) else record
        if stored is None:
            log_event(username, "LOGIN_FAILED", None, "FAILED", detail="unknown user")
            raise FSError("Login failed: unknown user.")
        if stored != password:
            log_event(username, "LOGIN_FAILED", None, "FAILED", detail="incorrect password")
            raise FSError("Login failed: incorrect password.")

        def mutate():
            data = self._prune(self._load())
            sessions = data["sessions"]
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            used = {s.get("client_id") for s in sessions.values()}
            client_id = None
            for i in range(1, self.max_clients + 1):
                if f"client{i}" not in used:
                    client_id = f"client{i}"
                    break
            if client_id is None:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": now_str(),
            }
            write_json(SESSIONS_FILE, data)
            return session_id, client_id

        session_id, client_id = run_locked(SESSIONS_LOCK, mutate, timeout=5.0)
        log_event(username, "LOGIN_SUCCESS", None, "SUCCESS", detail=f"client_id={client_id}")
        return session_id

    def logout(self, session_id):
        def mutate():
            data = self._load()
            session = data["sessions"].pop(session_id, None)
            if session is not None:
                write_json(SESSIONS_FILE, data)
            return session

        session = run_locked(SESSIONS_LOCK, mutate, timeout=5.0)
        return dict(session) if isinstance(session, dict) else None

    def get(self, session_id):
        if not isinstance(session_id, str):
            return None
        session = self._load()["sessions"].get(session_id)
        if not isinstance(session, dict) or not _pid_alive(session.get("pid")):
            return None
        return dict(session)

    def active_sessions(self):
        data = self._load()
        return [
            dict(s) for s in data["sessions"].values()
            if isinstance(s, dict) and _pid_alive(s.get("pid"))
        ]
