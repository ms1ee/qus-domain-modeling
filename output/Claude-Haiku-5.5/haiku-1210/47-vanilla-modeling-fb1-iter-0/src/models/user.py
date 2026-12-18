"""User model mapped to the `user` table."""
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
    def admin(self) -> bool:
        return bool(self.is_admin)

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

    def to_row(self) -> dict:
        """Display-safe representation (never includes the password hash)."""
        return {
            "StudentId": self.student_id,
            "Name": self.name,
            "IsAdmin": "Yes" if self.admin else "No",
            "tel": self.tel or "-",
            "CreateTime": self.create_time or "-",
        }
