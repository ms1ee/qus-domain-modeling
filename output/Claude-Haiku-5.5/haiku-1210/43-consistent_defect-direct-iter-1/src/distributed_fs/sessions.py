"""Shared session store (temp/sessions.json) used by all client processes."""
import os
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import SESSIONS_FILE


def _pid_alive(pid):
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


def _load():
    data = read_json(SESSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def _mutate(action):
    lock = FileLock("sessions", timeout=60.0)
    if not lock.acquire():
        raise FSError("Session store is busy. Please retry later.")
    try:
        data = _load()
        for sid in list(data):
            entry = data[sid]
            if not isinstance(entry, dict) or not _pid_alive(entry.get("pid")):
                del data[sid]
        result = action(data)
        write_json(SESSIONS_FILE, data)
        return result
    finally:
        lock.release()


def create_session(username, max_clients):
    """Create a new online session. Raises FSError if the client limit is reached."""

    def _add(data):
        active = [s for s in data.values() if isinstance(s, dict) and s.get("status") == "online"]
        if len(active) >= max_clients:
            raise FSError("Maximum number of clients reached.")
        session_id = uuid.uuid4().hex
        data[session_id] = {
            "client_id": f"client_{os.getpid()}",
            "username": username,
            "status": "online",
            "pid": os.getpid(),
            "login_time": time.time(),
        }
        return session_id

    return _mutate(_add)


def get_username(session_id):
    """Return the username of an online session, or None."""
    if not session_id:
        return None
    entry = _load().get(session_id)
    if not isinstance(entry, dict) or entry.get("status") != "online":
        return None
    if not _pid_alive(entry.get("pid")):
        return None
    return entry.get("username")


def remove_session(session_id):
    """Remove a session from the shared store."""

    def _remove(data):
        data.pop(session_id, None)

    _mutate(_remove)


def active_count():
    """Return the number of live online sessions."""
    count = 0
    for entry in _load().values():
        if isinstance(entry, dict) and entry.get("status") == "online" and _pid_alive(entry.get("pid")):
            count += 1
    return count
