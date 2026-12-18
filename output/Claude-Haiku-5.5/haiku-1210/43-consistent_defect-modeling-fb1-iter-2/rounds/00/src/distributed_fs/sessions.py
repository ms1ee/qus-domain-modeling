"""Shared session store (temp/sessions.json) protected by a file lock."""

import os
import uuid
from datetime import datetime

from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import SESSIONS_FILE, SESSIONS_LOCK_FILE

SESSION_BUSY_MESSAGE = "Session store is busy, please retry later."


def _pid_alive(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        kernel32.CloseHandle(handle)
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


def _lock():
    return FileLock(SESSIONS_LOCK_FILE, os.getpid(), wait=10.0,
                    busy_message=SESSION_BUSY_MESSAGE)


def _load_all():
    data = read_json(SESSIONS_FILE, [])
    return data if isinstance(data, list) else []


def _live(sessions):
    """Drop sessions whose owning process no longer exists."""
    return [s for s in sessions if _pid_alive(s.get("pid"))]


def active_sessions():
    with _lock():
        live = _live(_load_all())
        write_json(SESSIONS_FILE, live)
    return live


def register(client_id, username, max_clients):
    with _lock():
        live = _live(_load_all())
        if len(live) >= int(max_clients):
            raise FSError("Maximum number of clients reached.")
        record = {
            "session_id": uuid.uuid4().hex,
            "client_id": client_id,
            "username": username,
            "login_status": "online",
            "login_time": datetime.now().isoformat(timespec="seconds"),
            "pid": os.getpid(),
        }
        live.append(record)
        write_json(SESSIONS_FILE, live)
    return record


def find(session_id):
    for session in _load_all():
        if session.get("session_id") == session_id:
            return session
    return None


def unregister(session_id):
    with _lock():
        remaining = [s for s in _load_all() if s.get("session_id") != session_id]
        write_json(SESSIONS_FILE, remaining)
