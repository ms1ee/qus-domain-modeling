"""User domain model."""
from dataclasses import dataclass, field
from typing import Optional


def _opt(row, key):
    value = row.get(key)
    return None if value is None else str(value)


@dataclass
class User:
    student_id: str
    name: str
    password: str = field(repr=False)
    is_admin: int = 0
    tel: Optional[str] = None
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @property
    def is_administrator(self):
        return int(self.is_admin or 0) == 1

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=str(row["StudentId"]),
            name=str(row["Name"]),
            password=str(row["Password"]),
            is_admin=int(row.get("IsAdmin") or 0),
            tel=_opt(row, "tel"),
            create_time=_opt(row, "CreateTime"),
            update_time=_opt(row, "UpdateTime"),
        )
