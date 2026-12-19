"""JSON message format used for inter-process communication."""
import time
import uuid

PROTOCOL_VERSION = 1
STATUS_OK = 200
STATUS_ERROR = 400


def make_request(operation_type, user_id, target_file, parameters=None):
    """Build a request message."""
    return {
        "request_id": uuid.uuid4().hex,
        "version": PROTOCOL_VERSION,
        "operation_type": operation_type,
        "user_id": user_id,
        "target_file": target_file or "",
        "parameters": dict(parameters or {}),
        "timestamp": time.time(),
    }


def make_response(request_id, status_code, message, data=None):
    """Build a response message with status code, message and data."""
    return {
        "request_id": request_id,
        "status_code": status_code,
        "message": message,
        "data": data if data is not None else {},
    }
