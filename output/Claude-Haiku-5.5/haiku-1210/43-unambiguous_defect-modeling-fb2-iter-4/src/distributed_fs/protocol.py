"""Request / response message formats exchanged through temp/ files."""
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

STATUS_OK = 200
STATUS_BAD_REQUEST = 400
STATUS_UNAUTHORIZED = 401
STATUS_FORBIDDEN = 403
STATUS_NOT_FOUND = 404
STATUS_CONFLICT = 409
STATUS_BUSY = 423
STATUS_UNAVAILABLE = 503


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


@dataclass
class Request:
    request_id: str
    client_id: str
    operation_type: str
    user_identity: str
    target_file: str
    parameters: dict
    timestamp: float

    @classmethod
    def create(cls, client_id, operation_type, user_identity, target_file="", parameters=None):
        return cls(
            request_id=uuid.uuid4().hex,
            client_id=str(client_id),
            operation_type=str(operation_type),
            user_identity=str(user_identity),
            target_file=str(target_file or ""),
            parameters=dict(parameters or {}),
            timestamp=time.time(),
        )

    def to_dict(self):
        return asdict(self)


@dataclass
class Response:
    status_code: int
    message: str
    data: Any = None

    @property
    def ok(self):
        return self.status_code == STATUS_OK

    def to_dict(self):
        return asdict(self)
