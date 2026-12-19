"""User data model."""
from dataclasses import dataclass
from typing import Optional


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
        return bool(self.is_admin)

    @property
    def role_name(self):
        return "Administrator" if self.is_administrator else "Regular user"

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row.get("StudentId"),
            name=row.get("Name") or "",
            password=row.get("Password") or "",
            is_admin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
