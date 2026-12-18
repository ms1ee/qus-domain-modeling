"""User domain model."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    """A library user account. The password attribute holds the MD5 hash."""

    student_id: str
    name: str
    password: str
    is_admin: int = 0
    tel: Optional[str] = None
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @property
    def role(self) -> str:
        return "Administrator" if self.is_admin else "Regular User"

    @classmethod
    def from_row(cls, row: dict) -> "User":
        return cls(
            student_id=row["StudentId"],
            name=row["Name"],
            password=row["Password"],
            is_admin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    def to_dict(self) -> dict:
        return {
            "StudentId": self.student_id,
            "Name": self.name,
            "Role": self.role,
            "Tel": self.tel,
            "CreateTime": self.create_time,
        }
