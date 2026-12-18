"""Simple data carriers shared between modules."""
from dataclasses import dataclass, field


@dataclass
class IntegrityReport:
    file_name: str
    file_exists: bool
    content_intact: bool
    replica_consistency_status: str
    replica_states: dict = field(default_factory=dict)
