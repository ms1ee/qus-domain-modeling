"""Message formats exchanged between client, proxy and storage servers."""

import time
import uuid


def build_request(client_id, username, operation_type, target_file, parameters=None):
    """Build a request record: operation type, user identity, target and parameters."""
    return {
        "request_id": uuid.uuid4().hex,
        "client_id": str(client_id),
        "username": username,
        "operation_type": operation_type,
        "target_file": target_file,
        "parameters": parameters or {},
        "timestamp": time.time(),
    }


def make_response(status_code, message, data=None):
    """Build a response record with status code, message and data."""
    return {"status_code": status_code, "message": message, "data": data}
