"""User domain model mapped to the `user` table."""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class User:
    student_id: str
    name: str
    password: str = field(default="", repr=False)  # MD5 hash, never printed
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
            student_id=row.get("StudentId"),
            name=row.get("Name"),
            password=row.get("Password") or "",
            is_admin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
