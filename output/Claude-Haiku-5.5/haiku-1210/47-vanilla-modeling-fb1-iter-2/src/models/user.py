"""User domain model."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    """A library account (regular user or administrator)."""

    student_id: str
    name: str
    password: str
    is_admin: int = 0
    tel: Optional[str] = None
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @property
    def admin(self) -> bool:
        return int(self.is_admin or 0) == 1

    @property
    def role_name(self) -> str:
        return "Administrator" if self.admin else "Regular user"

    @classmethod
    def from_row(cls, row) -> "User":
        return cls(
            student_id=row["StudentId"],
            name=row["Name"],
            password=row["Password"],
            is_admin=int(row["IsAdmin"] or 0),
            tel=row["tel"],
            create_time=row["CreateTime"],
            update_time=row["UpdateTime"],
        )
