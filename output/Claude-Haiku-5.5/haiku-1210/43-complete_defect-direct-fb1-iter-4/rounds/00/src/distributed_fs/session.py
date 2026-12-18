"""Shared session records (temp/sessions.json)."""

import os

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import SESSIONS_FILE


def load_sessions():
    data = read_json(SESSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def save_sessions(sessions):
    write_json(SESSIONS_FILE, sessions)


def pid_alive(pid):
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


def prune_sessions(sessions):
    """Keep only online sessions whose owning process is still alive."""
    kept = {}
    for session_id, session in sessions.items():
        if isinstance(session, dict) and session.get("status") == "online" and pid_alive(session.get("pid")):
            kept[session_id] = session
    return kept
