"""Request/response records and operation queue files kept in temp/."""
import os
import time
import uuid
from dataclasses import asdict, dataclass, field

from distributed_fs import paths, settings


@dataclass
class Request:
    request_id: str
    client_id: str
    user_id: str
    operation_type: str
    target_file: str
    parameters: dict = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)

    @classmethod
    def create(cls, client_id, user_id, operation_type, target_file, parameters=None):
        return cls(
            request_id=uuid.uuid4().hex,
            client_id=client_id,
            user_id=user_id,
            operation_type=operation_type,
            target_file=target_file,
            parameters=dict(parameters or {}),
            timestamp=time.time(),
        )

    def to_dict(self):
        return asdict(self)


@dataclass
class Response:
    status_code: int
    message: str
    data: object = None

    def to_dict(self):
        return asdict(self)


def enqueue(request):
    """Create an operation queue file in temp/ and return its path."""
    stamp = int(request.timestamp * 1000)
    file_name = "queue_%d_%s_%s_%s.json" % (
        stamp,
        request.client_id,
        request.operation_type,
        request.request_id[:8],
    )
    path = os.path.join(paths.TEMP_DIR, file_name)
    record = {
        "client_id": request.client_id,
        "user_id": request.user_id,
        "request_timestamp": time.strftime(
            "%Y-%m-%d %H:%M:%S", time.localtime(request.timestamp)
        ),
        "operation_type": request.operation_type,
        "target_file": request.target_file,
        "status": "QUEUED",
        "request": request.to_dict(),
        "response": None,
    }
    settings.write_json(path, record)
    return path


def complete(path, response):
    """Record the response in the queue file. The file stays in temp/."""
    record = settings.read_json(path, None)
    if not isinstance(record, dict):
        return
    record["status"] = "COMPLETED" if 200 <= response.status_code < 400 else "FAILED"
    record["response"] = response.to_dict()
    settings.write_json(path, record)
