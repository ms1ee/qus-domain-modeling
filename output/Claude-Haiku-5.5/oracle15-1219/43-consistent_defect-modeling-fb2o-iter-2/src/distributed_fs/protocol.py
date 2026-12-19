"""Request and response messages exchanged between client, proxy and storage layers."""
import time
import uuid
from dataclasses import asdict, dataclass, field


def _new_request_id():
    return f"{int(time.time() * 1000)}_{uuid.uuid4().hex[:8]}"


@dataclass
class Request:
    operation_type: str
    user_identity: str = ""
    target_file: str = ""
    parameters: dict = field(default_factory=dict)
    request_id: str = field(default_factory=_new_request_id)

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        return cls(
            operation_type=data.get("operation_type", ""),
            user_identity=data.get("user_identity", ""),
            target_file=data.get("target_file", ""),
            parameters=dict(data.get("parameters", {})),
            request_id=data.get("request_id", _new_request_id()),
        )


@dataclass
class Response:
    status_code: int
    message: str
    data: object = None

    def to_dict(self):
        return asdict(self)

    @property
    def ok(self):
        return self.status_code == 200
