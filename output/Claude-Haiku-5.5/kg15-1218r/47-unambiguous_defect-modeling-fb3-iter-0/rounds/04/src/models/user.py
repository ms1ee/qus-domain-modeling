"""User domain model."""

from dataclasses import dataclass

ROLE_USER = "Regular User"
ROLE_ADMIN = "Administrator"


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
    def is_administrator(self) -> bool:
        return int(self.is_admin or 0) == 1

    @property
    def role_name(self) -> str:
        return ROLE_ADMIN if self.is_administrator else ROLE_USER

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=str(row.get("StudentId") or ""),
            name=str(row.get("Name") or ""),
            password=str(row.get("Password") or ""),
            is_admin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
