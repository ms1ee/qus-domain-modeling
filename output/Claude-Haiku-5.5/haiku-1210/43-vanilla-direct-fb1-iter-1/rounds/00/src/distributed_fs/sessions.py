"""Shared session registry stored in temp/sessions.json."""

import os

from distributed_fs.errors import FSError
from distributed_fs.filelock import transact_json
from distributed_fs.settings import SESSIONS_FILE


class SessionStore:
    def __init__(self, max_clients):
        self.max_clients = int(max_clients)

    @staticmethod
    def _alive(pid):
        """Check whether a process still exists (POSIX only; other platforms assume alive)."""
        if os.name != "posix":
            return True
        try:
            pid = int(pid)
        except (TypeError, ValueError):
            return False
        if pid <= 0:
            return False
        if pid == os.getpid():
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

    def _transact(self, fn):
        def mutate(data):
            sessions = data.get("sessions")
            if not isinstance(sessions, dict):
                sessions = {}
                data["sessions"] = sessions
            for sid in list(sessions):
                record = sessions[sid] if isinstance(sessions[sid], dict) else {}
                if not self._alive(record.get("pid")):
                    del sessions[sid]
            return fn(sessions)

        return transact_json(
            "sessions",
            SESSIONS_FILE,
            {"sessions": {}},
            mutate,
            "Session store is busy. Please retry later.",
        )

    def add(self, session_id, record):
        def fn(sessions):
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            sessions[session_id] = record

        self._transact(fn)

    def remove(self, session_id):
        self._transact(lambda sessions: sessions.pop(session_id, None))

    def get(self, session_id):
        def fn(sessions):
            record = sessions.get(session_id)
            return dict(record) if isinstance(record, dict) else None

        return self._transact(fn)

    def active(self):
        return self._transact(lambda sessions: [dict(v) for v in sessions.values() if isinstance(v, dict)])
