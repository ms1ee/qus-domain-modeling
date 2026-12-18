"""User domain model."""
from dataclasses import dataclass, field

ROLE_REGULAR = "Regular User"
ROLE_ADMIN = "Administrator"


@dataclass
class User:
    student_id: str
    name: str
    password: str = field(repr=False)
    is_admin: int = 0
    tel: str | None = None
    create_time: str | None = None
    update_time: str | None = None

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row.get("StudentId"),
            name=row.get("Name") or "",
            password=row.get("Password") or "",
            is_admin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    @property
    def is_administrator(self):
        return self.is_admin == 1

    @property
    def role_name(self):
        return ROLE_ADMIN if self.is_administrator else ROLE_REGULAR
