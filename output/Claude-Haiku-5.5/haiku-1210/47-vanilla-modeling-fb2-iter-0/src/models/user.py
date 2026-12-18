"""User domain model."""
from dataclasses import dataclass, field

from utils.validators import validator  # noqa: F401  (keeps import graph simple)


@dataclass
class User:
    student_id: str
    name: str
    password: str = field(default="", repr=False)
    is_admin: int = 0
    tel: str | None = None
    create_time: str | None = None
    update_time: str | None = None

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row.get("StudentId"),
            name=row.get("Name"),
            password=row.get("Password") or "",
            is_admin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    @property
    def admin(self):
        return int(self.is_admin or 0) == 1

    @property
    def role_name(self):
        return "Administrator" if self.admin else "Regular User"

    def to_dict(self):
        """Public representation without the password hash."""
        return {
            "StudentId": self.student_id,
            "Name": self.name,
            "IsAdmin": int(self.is_admin or 0),
            "Role": self.role_name,
            "tel": self.tel,
            "CreateTime": self.create_time,
            "UpdateTime": self.update_time,
        }
