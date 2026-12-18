"""Shared session store (temp/sessions.json) used to track active clients."""

import os
import time
import uuid

from distributed_fs.config import SESSIONS_FILE, read_json, write_json_atomic
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock


def _load():
    data = read_json(SESSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def _pid_alive(pid):
    if not isinstance(pid, int):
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


def _prune(sessions):
    return {sid: s for sid, s in sessions.items() if _pid_alive(s.get("pid"))}


def register(username, max_clients, stale_after):
    """Create a new online session. Raises FSError when the client limit is reached."""
    with FileLock("sessions", wait_timeout=stale_after, stale_after=stale_after,
                  busy_message="Session store is busy, please retry later."):
        sessions = _prune(_load())
        if len(sessions) >= max_clients:
            raise FSError("Maximum number of clients reached.")
        used = {s.get("client_id") for s in sessions.values()}
        client_id = next(i for i in range(1, max_clients + 1) if i not in used)
        session_id = uuid.uuid4().hex
        sessions[session_id] = {
            "session_id": session_id,
            "client_id": client_id,
            "username": username,
            "pid": os.getpid(),
            "status": "online",
            "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        write_json_atomic(SESSIONS_FILE, sessions)
    return session_id


def unregister(session_id):
    with FileLock("sessions", stale_after=30,
                  busy_message="Session store is busy, please retry later."):
        sessions = _prune(_load())
        sessions.pop(session_id, None)
        write_json_atomic(SESSIONS_FILE, sessions)


def get_session(session_id):
    """Return the online session dict, or None if it does not exist."""
    if not session_id:
        return None
    session = _load().get(session_id)
    if session is None or not _pid_alive(session.get("pid")):
        return None
    return session


def list_sessions():
    sessions = list(_prune(_load()).values())
    return sorted(sessions, key=lambda s: s.get("client_id", 0))
