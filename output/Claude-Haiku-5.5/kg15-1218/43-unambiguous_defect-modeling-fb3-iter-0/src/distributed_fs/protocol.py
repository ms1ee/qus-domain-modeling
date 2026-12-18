"""Inter-process message structures: operation requests and responses."""
from dataclasses import asdict, dataclass, field


@dataclass
class OperationRequest:
    """A request issued by a client to the proxy."""

    request_id: str
    client_id: str
    request_timestamp: float
    operation_type: str
    target_file: str
    parameters: dict = field(default_factory=dict)

    def to_dict(self):
        return asdict(self)


@dataclass
class Response:
    """A response returned by the proxy: status code, message and data."""

    status_code: int
    message: str
    data: object = None

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        return cls(
            status_code=int(data.get("status_code", 500)),
            message=str(data.get("message", "")),
            data=data.get("data"),
        )
