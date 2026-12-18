"""Shared session store (temp/sessions.json) used to track connected clients."""

import os
import time
import uuid

from distributed_fs.config import SESSIONS_FILE
from distributed_fs.jsonstore import read_json, update_json


def pid_alive(pid):
    """Return True if the process with ``pid`` appears to be running."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":  # pragma: no cover - cannot probe cheaply on Windows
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


def _prune(sessions, drop_pid=None):
    for sid in list(sessions):
        rec = sessions[sid]
        if not pid_alive(rec.get("pid")) or (drop_pid is not None and rec.get("pid") == drop_pid):
            del sessions[sid]


def register_session(username, max_clients):
    """Register a new online session. Returns the session id, or None if the limit is reached."""
    pid = os.getpid()
    session_id = uuid.uuid4().hex

    def mutate(sessions):
        _prune(sessions, drop_pid=pid)
        if len(sessions) >= int(max_clients):
            return None
        sessions[session_id] = {
            "session_id": session_id,
            "client_id": f"client_{pid}",
            "pid": pid,
            "username": username,
            "status": "online",
            "login_time": time.time(),
        }
        return session_id

    return update_json(SESSIONS_FILE, {}, mutate)


def remove_session(session_id):
    def mutate(sessions):
        return sessions.pop(session_id, None)

    return update_json(SESSIONS_FILE, {}, mutate)


def get_session(session_id):
    if not session_id:
        return None
    rec = read_json(SESSIONS_FILE, {}).get(session_id)
    if rec is None or not pid_alive(rec.get("pid")):
        return None
    return rec


def list_online_sessions():
    sessions = read_json(SESSIONS_FILE, {})
    live = [
        rec for rec in sessions.values()
        if rec.get("status") == "online" and pid_alive(rec.get("pid"))
    ]
    return sorted(live, key=lambda r: r.get("login_time", 0))
