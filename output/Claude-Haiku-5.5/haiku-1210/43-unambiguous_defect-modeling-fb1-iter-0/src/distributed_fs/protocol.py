"""Request and response records exchanged through temp/ JSON files."""
import uuid
from datetime import datetime


def iso_now():
    return datetime.now().isoformat(timespec="milliseconds")


class Response:
    """Response carrying a status code, a message and optional data."""

    def __init__(self, status_code, message="", data=None):
        self.status_code = int(status_code)
        self.message = message
        self.data = data

    def to_dict(self):
        return {"status_code": self.status_code, "message": self.message, "data": self.data}


def make_request(operation_type, user_identity, target_file=None, parameters=None):
    """Build a request record with a unique id and timestamp."""
    return {
        "request_id": uuid.uuid4().hex,
        "operation_type": operation_type,
        "user_identity": user_identity,
        "target_file": target_file,
        "parameters": dict(parameters or {}),
        "timestamp": iso_now(),
    }
