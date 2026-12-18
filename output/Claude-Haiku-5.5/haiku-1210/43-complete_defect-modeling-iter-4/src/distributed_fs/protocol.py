"""Inter-process message structures and operation queue files in temp/."""
import json
import os
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

from .config_store import write_json
from .paths import TEMP_DIR


@dataclass
class Request:
    request_id: str
    operation_type: str
    user_identity: str
    target_file: Optional[str] = None
    parameters: dict = field(default_factory=dict)

    def to_dict(self):
        return asdict(self)


@dataclass
class Response:
    status_code: int
    message: str
    data: Any = None

    def to_dict(self):
        return asdict(self)

    @classmethod
    def ok(cls, message, data=None):
        return cls(200, message, data)

    @classmethod
    def error(cls, message, data=None):
        return cls(400, message, data)


def enqueue_operation(client_id, operation_type, target_file=None, user_identity=None):
    """Create an operation queue file in temp/ and return its path.

    The file is kept in temp/ after the operation completes; its status is
    updated by complete_operation().
    """
    os.makedirs(TEMP_DIR, exist_ok=True)
    now = time.time()
    request = Request(
        request_id=uuid.uuid4().hex,
        operation_type=operation_type,
        user_identity=user_identity or "-",
        target_file=target_file,
        parameters={},
    )
    entry = request.to_dict()
    entry.update({
        "client_id": client_id,
        "request_timestamp": now,
        "request_time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
        "status": "QUEUED",
    })
    name = (f"queue_{int(now * 1000000)}_{client_id}_{operation_type}_"
            f"{request.request_id[:8]}.json")
    path = os.path.join(TEMP_DIR, name)
    write_json(path, entry)
    return path


def complete_operation(path, status):
    """Update the status field of an operation queue file."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            entry = json.load(handle)
    except (OSError, ValueError):
        return
    entry["status"] = status
    entry["completed_at"] = time.time()
    try:
        write_json(path, entry)
    except OSError:
        pass
