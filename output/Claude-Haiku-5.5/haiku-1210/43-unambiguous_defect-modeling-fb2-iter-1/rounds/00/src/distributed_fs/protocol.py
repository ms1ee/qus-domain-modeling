"""Request/response messages and error definitions shared by proxy and clients."""

import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

STATUS_OK = 0
STATUS_ERROR = 1
STATUS_PERMISSION_DENIED = 2
STATUS_NOT_FOUND = 3
STATUS_BUSY = 4
STATUS_NOT_LOGGED_IN = 5
STATUS_MAX_CLIENTS = 6
STATUS_AUTH_FAILED = 7


class FSError(Exception):
    """Business error raised by the file system; message is shown to the user."""

    def __init__(self, message, status_code=STATUS_ERROR):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass
class Request:
    operation_type: str
    user_id: str
    client_id: str
    target_file: str = ""
    parameters: dict = field(default_factory=dict)
    request_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    timestamp: float = field(default_factory=time.time)

    def to_dict(self):
        return asdict(self)


@dataclass
class Response:
    status_code: int = STATUS_OK
    message: str = ""
    data: Any = None

    @property
    def ok(self):
        return self.status_code == STATUS_OK

    def to_dict(self):
        return asdict(self)
