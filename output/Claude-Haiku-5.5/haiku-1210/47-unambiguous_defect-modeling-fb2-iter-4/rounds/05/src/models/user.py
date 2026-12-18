"""User domain model."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    student_id: str
    name: str
    password: str
    is_admin: int
    tel: Optional[str]
    create_time: Optional[str]
    update_time: Optional[str]

    @property
    def is_admin_user(self):
        return bool(self.is_admin)

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row["StudentId"],
            name=row["Name"],
            password=row["Password"],
            is_admin=int(row["IsAdmin"] or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
