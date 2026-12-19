"""User domain model (maps to the `user` table)."""
from dataclasses import dataclass


@dataclass
class User:
    student_id: str
    name: str
    password_hash: str
    is_admin: bool = False
    tel: str | None = None
    create_time: str | None = None
    update_time: str | None = None

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row["StudentId"],
            name=row["Name"],
            password_hash=row["Password"],
            is_admin=bool(row["IsAdmin"]),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    @property
    def role_name(self):
        return "Administrator" if self.is_admin else "Regular User"
