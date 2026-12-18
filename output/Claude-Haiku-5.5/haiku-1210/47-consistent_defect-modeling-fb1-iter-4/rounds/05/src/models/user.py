"""User domain model."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    student_id: str
    name: str
    password: str
    is_admin: int = 0
    contact: Optional[str] = None
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @property
    def admin(self):
        return int(self.is_admin or 0) == 1

    @property
    def role_name(self):
        return "Administrator" if self.admin else "Regular user"

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row["StudentId"],
            name=row["Name"],
            password=row["Password"],
            is_admin=int(row.get("IsAdmin") or 0),
            contact=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
