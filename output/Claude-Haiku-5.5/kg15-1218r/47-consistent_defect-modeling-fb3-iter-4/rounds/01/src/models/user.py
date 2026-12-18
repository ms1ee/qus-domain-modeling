"""User domain model."""
from dataclasses import dataclass


@dataclass
class User:
    """A library user account (regular user or administrator)."""

    student_id: str
    name: str
    password: str
    is_admin: bool = False
    tel: str | None = None
    create_time: str | None = None
    update_time: str | None = None

    @property
    def role(self) -> str:
        return "Administrator" if self.is_admin else "Regular User"

    @classmethod
    def from_row(cls, row: dict) -> "User":
        return cls(
            student_id=str(row["StudentId"]),
            name=str(row["Name"]),
            password=str(row["Password"]),
            is_admin=bool(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
