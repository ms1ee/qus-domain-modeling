"""Request and response message definitions for proxy/client communication."""
import json
import time
import uuid
from dataclasses import dataclass, field, asdict

STATUS_OK = 0
STATUS_ERROR = 1
STATUS_UNAUTHORIZED = 401
STATUS_DENIED = 403
STATUS_NOT_FOUND = 404
STATUS_CONFLICT = 409
STATUS_BUSY = 423
STATUS_UNAVAILABLE = 503


@dataclass
class Request:
    operation_type: str
    user_id: str
    parameters: dict = field(default_factory=dict)
    request_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    timestamp: float = field(default_factory=time.time)

    def to_json(self):
        return json.dumps(asdict(self), sort_keys=True)


@dataclass
class Response:
    status_code: int
    message: str = ""
    data: str = ""

    @property
    def ok(self):
        return self.status_code == STATUS_OK

    def to_json(self):
        return json.dumps(asdict(self), sort_keys=True)
