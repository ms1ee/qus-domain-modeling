"""User domain model."""
from dataclasses import dataclass, field


@dataclass
class User:
    student_id: str
    name: str
    password: str = field(default="", repr=False)
    is_admin: int = 0
    tel: str | None = None
    create_time: str | None = None
    update_time: str | None = None

    @property
    def is_admin_user(self) -> bool:
        return int(self.is_admin or 0) == 1

    @property
    def role(self) -> str:
        return "Administrator" if self.is_admin_user else "Regular User"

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
