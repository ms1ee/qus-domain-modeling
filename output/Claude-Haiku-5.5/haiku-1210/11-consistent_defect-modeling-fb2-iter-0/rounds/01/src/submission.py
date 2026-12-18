"""Submitter identity and submission records for command-line runs."""

import re
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Optional


@dataclass
class Submitter:
    employee_id: str
    name: str


@dataclass
class Submission:
    submission_id: str
    timestamp: str
    identity_mark: str

    def to_dict(self) -> dict:
        return asdict(self)


def _sanitize(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text.strip()).strip("_")


def build_identity_mark(employee_id: Optional[str], name: Optional[str]) -> str:
    """Build a file-safe identity mark from employee ID and name."""
    parts = []
    if employee_id:
        parts.append(_sanitize(employee_id))
    if name:
        parts.append(_sanitize(name))
    parts = [p for p in parts if p]
    return "_".join(parts) if parts else "anonymous"


def create_submission(employee_id: Optional[str] = None,
                      name: Optional[str] = None) -> Submission:
    """Create a submission record stamped with the current UTC time."""
    if employee_id is not None and not str(employee_id).strip():
        raise ValueError("employee_id must not be blank")
    if name is not None and not str(name).strip():
        raise ValueError("name must not be blank")
    return Submission(
        submission_id=uuid.uuid4().hex,
        timestamp=datetime.now(timezone.utc).isoformat(),
        identity_mark=build_identity_mark(employee_id, name),
    )
