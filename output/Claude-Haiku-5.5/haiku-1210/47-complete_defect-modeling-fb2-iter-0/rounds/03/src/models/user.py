"""User domain model."""

from dataclasses import dataclass, field


@dataclass
class User:
    student_id: str
    name: str
    password: str = field(repr=False)
    is_admin: int = 0
    tel: str | None = None
    create_time: str | None = None
    update_time: str | None = None

    @property
    def admin(self) -> bool:
        return int(self.is_admin or 0) == 1

    @property
    def role_name(self) -> str:
        return "Administrator" if self.admin else "Regular User"

    @classmethod
    def from_row(cls, row: dict) -> "User":
        return cls(
            student_id=row.get("StudentId") or "",
            name=row.get("Name") or "",
            password=row.get("Password") or "",
            is_admin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
