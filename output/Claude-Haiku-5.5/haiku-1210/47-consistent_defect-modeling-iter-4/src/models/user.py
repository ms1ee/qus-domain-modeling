"""User domain model."""
from dataclasses import dataclass


@dataclass
class User:
    student_id: str
    name: str
    password_hash: str
    is_admin: int = 0
    tel: str | None = None
    create_time: str | None = None
    update_time: str | None = None

    @property
    def is_administrator(self):
        return int(self.is_admin or 0) == 1

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row["StudentId"],
            name=row["Name"],
            password_hash=row["Password"],
            is_admin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    def to_dict(self):
        """Display-safe dictionary (never includes the password hash)."""
        return {
            "StudentId": self.student_id,
            "Name": self.name,
            "IsAdmin": self.is_admin,
            "tel": self.tel or "",
            "CreateTime": self.create_time or "",
            "UpdateTime": self.update_time or "",
        }
