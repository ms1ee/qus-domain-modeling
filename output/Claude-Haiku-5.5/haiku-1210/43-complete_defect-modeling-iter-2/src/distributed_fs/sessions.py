"""Shared session store (temp/sessions.json) used by all client processes."""
import os
import uuid
from dataclasses import asdict, dataclass

from distributed_fs import settings
from distributed_fs.exceptions import LimitError
from distributed_fs.filelock import FileLock


@dataclass
class Session:
    session_id: str
    client_id: str
    username: str
    login_status: str
    pid: int
    login_time: str

    def to_dict(self):
        return asdict(self)

    @staticmethod
    def from_dict(data):
        return Session(
            session_id=data["session_id"],
            client_id=data["client_id"],
            username=data["username"],
            login_status=data.get("login_status", "online"),
            pid=int(data.get("pid", 0)),
            login_time=data.get("login_time", ""),
        )


def _pid_alive(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        return True  # liveness check not available in the standard library
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class SessionStore:
    LOCK_NAME = "sessions_store"

    def __init__(self, max_clients, timeout_seconds):
        self.max_clients = int(max_clients)
        self.timeout_seconds = int(timeout_seconds)
        self.path = settings.SESSIONS_FILE

    def _read_raw(self):
        data = settings.read_json(self.path, {"sessions": []})
        items = data.get("sessions", []) if isinstance(data, dict) else []
        return [item for item in items if isinstance(item, dict)]

    def _write_raw(self, items):
        settings.write_json_atomic(self.path, {"sessions": items})

    @staticmethod
    def _alive(items):
        return [
            item
            for item in items
            if item.get("login_status") == "online" and _pid_alive(item.get("pid"))
        ]

    def create(self, username, client_id):
        with FileLock(
            self.LOCK_NAME,
            self.timeout_seconds,
            busy_message="Session store is busy, please retry later.",
        ):
            items = self._alive(self._read_raw())
            if len(items) >= self.max_clients:
                raise LimitError("Maximum number of clients reached.")
            session = Session(
                session_id=f"S{os.getpid()}-{uuid.uuid4().hex[:8]}",
                client_id=client_id,
                username=username,
                login_status="online",
                pid=os.getpid(),
                login_time=settings.now_iso(),
            )
            items.append(session.to_dict())
            self._write_raw(items)
            return session

    def get(self, session_id):
        for item in self._alive(self._read_raw()):
            if item.get("session_id") == session_id:
                return Session.from_dict(item)
        return None

    def remove(self, session_id):
        with FileLock(
            self.LOCK_NAME,
            self.timeout_seconds,
            busy_message="Session store is busy, please retry later.",
        ):
            items = [
                item for item in self._read_raw() if item.get("session_id") != session_id
            ]
            self._write_raw(items)

    def list_active(self):
        return [Session.from_dict(item) for item in self._alive(self._read_raw())]
