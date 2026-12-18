"""User domain model."""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class User:
    student_id: str
    name: str
    password: str = field(repr=False)  # MD5 hash, never displayed
    is_admin: int = 0
    tel: Optional[str] = None
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @property
    def is_administrator(self) -> bool:
        return int(self.is_admin or 0) == 1

    @property
    def role(self) -> str:
        return "Administrator" if self.is_administrator else "Regular User"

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
