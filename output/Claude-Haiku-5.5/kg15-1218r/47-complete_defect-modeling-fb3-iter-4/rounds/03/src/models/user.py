"""User domain model."""

from dataclasses import dataclass
from typing import Optional


def _text(value):
    return None if value is None else str(value)


@dataclass
class User:
    student_id: str
    name: str
    password: str
    is_admin: int = 0
    tel: Optional[str] = None
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @property
    def is_administrator(self):
        return int(self.is_admin or 0) == 1

    @property
    def role_name(self):
        return "Administrator" if self.is_administrator else "Regular user"

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=str(row.get("StudentId")),
            name=row.get("Name") or "",
            password=row.get("Password") or "",
            is_admin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=_text(row.get("CreateTime")),
            update_time=_text(row.get("UpdateTime")),
        )

    def to_dict(self):
        return {
            "StudentId": self.student_id,
            "Name": self.name,
            "Role": self.role_name,
            "Tel": self.tel or "",
            "CreateTime": self.create_time or "",
        }
