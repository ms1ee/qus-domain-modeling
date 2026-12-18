"""User identity and submission records."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass(frozen=True)
class User:
    """A team member identified by employee ID and name."""

    employee_id: str
    name: str


@dataclass(frozen=True)
class Submission:
    """A recorded run submitted by a user (or anonymously)."""

    submission_id: str
    timestamp: datetime
    user: Optional[User]


def create_submission(employee_id: Optional[str] = None,
                      name: Optional[str] = None) -> Submission:
    """Create a submission record.

    If neither ``employee_id`` nor ``name`` is given, the submission is
    anonymous and ``user`` is None. Missing half of the identity is filled
    with "anonymous".
    """
    employee_id = (employee_id or "").strip()
    name = (name or "").strip()
    user = None
    if employee_id or name:
        user = User(employee_id or "anonymous", name or "anonymous")
    return Submission(
        submission_id=uuid.uuid4().hex,
        timestamp=datetime.now(),
        user=user,
    )
