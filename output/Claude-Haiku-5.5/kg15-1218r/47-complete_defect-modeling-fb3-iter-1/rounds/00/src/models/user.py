"""User domain model."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    student_id: str
    name: str
    password: str
    is_admin: bool = False
    tel: Optional[str] = None
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        data = dict(row)
        return cls(
            student_id=data["StudentId"],
            name=data["Name"],
            password=data["Password"],
            is_admin=bool(data.get("IsAdmin") or 0),
            tel=data.get("tel"),
            create_time=data.get("CreateTime"),
            update_time=data.get("UpdateTime"),
        )

    def role_name(self):
        return "Administrator" if self.is_admin else "Regular User"
