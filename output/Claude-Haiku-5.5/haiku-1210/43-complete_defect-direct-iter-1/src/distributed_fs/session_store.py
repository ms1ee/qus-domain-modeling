"""Shared session registry (temp/sessions.json) used by all client processes."""

import os

from distributed_fs import paths
from distributed_fs.json_store import JsonStore


class ClientLimitError(Exception):
    """Raised when the maximum number of concurrent clients is reached."""


_STORE = JsonStore(paths.SESSIONS_FILE, "sessions", lambda: {"sessions": {}})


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


def register(record, max_clients):
    """Register a new online session, enforcing the client limit."""
    def mutate(data):
        sessions = data.setdefault("sessions", {})
        for sid in list(sessions):
            if not _pid_alive(sessions[sid].get("pid")):
                del sessions[sid]
        active = [r for r in sessions.values() if r.get("status") == "online"]
        if len(active) >= max_clients:
            raise ClientLimitError("Maximum number of clients reached.")
        sessions[record["session_id"]] = record
    _STORE.update(mutate)


def unregister(session_id):
    def mutate(data):
        data.setdefault("sessions", {}).pop(session_id, None)
    _STORE.update(mutate)


def get(session_id):
    return _STORE.read().get("sessions", {}).get(session_id)


def online_sessions():
    result = []
    for record in _STORE.read().get("sessions", {}).values():
        if record.get("status") == "online" and _pid_alive(record.get("pid")):
            result.append(record)
    return result
