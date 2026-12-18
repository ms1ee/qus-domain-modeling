"""Request and response records exchanged between client and proxy."""
import time
import uuid
from dataclasses import asdict, dataclass, field


@dataclass
class Request:
    operation: str
    target_file: str
    client_id: str
    user_id: str
    parameters: dict = field(default_factory=dict)
    request_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    timestamp: float = field(default_factory=time.time)

    def to_dict(self):
        data = asdict(self)
        data["timestamp"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.timestamp))
        return data


@dataclass
class Response:
    status_code: int
    message: str
    data: object = None

    def to_dict(self):
        return asdict(self)
