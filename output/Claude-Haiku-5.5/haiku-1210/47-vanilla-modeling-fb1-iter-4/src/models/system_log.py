"""System log entry model."""
from dataclasses import dataclass


@dataclass
class SystemLog:
    """A parsed entry from logs/system.log."""

    operation_time: str
    operation_type: str
    operation_content: str
