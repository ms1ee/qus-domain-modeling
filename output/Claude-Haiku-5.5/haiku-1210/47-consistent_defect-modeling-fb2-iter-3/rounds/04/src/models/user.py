"""User domain model."""
from dataclasses import dataclass
from typing import Optional

from config.settings import BORROW_LIMIT_ADMIN, BORROW_LIMIT_USER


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
        return "Administrator" if self.is_administrator else "Regular User"

    @property
    def borrow_limit(self):
        return BORROW_LIMIT_ADMIN if self.is_administrator else BORROW_LIMIT_USER

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row["StudentId"],
            name=row["Name"],
            password=row["Password"],
            is_admin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
