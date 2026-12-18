"""User domain model."""
from dataclasses import dataclass


@dataclass
class User:
    student_id: str
    name: str
    password: str
    is_admin: int = 0
    tel: str | None = None
    create_time: str | None = None
    update_time: str | None = None

    @property
    def is_admin_user(self) -> bool:
        return int(self.is_admin or 0) == 1

    @property
    def role_label(self) -> str:
        return "Administrator" if self.is_admin_user else "Regular user"

    @classmethod
    def from_row(cls, row: dict) -> "User":
        return cls(
            student_id=str(row["StudentId"]),
            name=row["Name"],
            password=row["Password"],
            is_admin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    def to_dict(self) -> dict:
        """Export representation (the password hash is intentionally excluded)."""
        return {
            "StudentId": self.student_id,
            "Name": self.name,
            "IsAdmin": self.is_admin,
            "tel": self.tel or "",
            "CreateTime": self.create_time or "",
            "UpdateTime": self.update_time or "",
        }
