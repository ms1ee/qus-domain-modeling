"""Shared session management for up to N concurrent client processes."""
import os
import time
import uuid

from distributed_fs.config_store import verify_user
from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json, update_json
from distributed_fs.logger import log_event
from distributed_fs.paths import SESSIONS_FILE

SESSION_LOCK_NAME = "sessions"


def _process_alive(pid):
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


def _prune(sessions):
    for sid in list(sessions):
        if not _process_alive(sessions[sid].get("pid")):
            del sessions[sid]


class SessionManager:
    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    def login(self, username, password, client_id, pid):
        if not verify_user(username, password):
            log_event(username, "LOGIN_FAILED", "-", "FAILURE", "invalid credentials")
            raise FSError("Invalid username or password.")

        def mutate(sessions):
            _prune(sessions)
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            sid = uuid.uuid4().hex
            sessions[sid] = {
                "session_id": sid,
                "client_id": client_id,
                "username": username,
                "pid": pid,
                "loginStatus": "online",
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            return sid

        try:
            session_id = update_json(SESSIONS_FILE, SESSION_LOCK_NAME, {}, mutate)
        except FSError as exc:
            log_event(username, "LOGIN_FAILED", "-", "FAILURE", str(exc))
            raise
        log_event(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client={client_id}")
        return session_id

    def get_username(self, session_id):
        sessions = read_json(SESSIONS_FILE, {})
        entry = sessions.get(session_id) if isinstance(sessions, dict) else None
        if not entry or not _process_alive(entry.get("pid")):
            raise FSError("Not logged in. Please login first.")
        return entry["username"]

    def logout(self, session_id):
        def mutate(sessions):
            entry = sessions.pop(session_id, None)
            return entry["username"] if entry else None

        username = update_json(SESSIONS_FILE, SESSION_LOCK_NAME, {}, mutate)
        if username:
            log_event(username, "LOGOUT", "-", "SUCCESS", "")
        return username

    def active_sessions(self):
        sessions = read_json(SESSIONS_FILE, {})
        if not isinstance(sessions, dict):
            return []
        return [e for e in sessions.values() if _process_alive(e.get("pid"))]
