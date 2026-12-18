"""User entity (maps to the `user` table)."""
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
    def studentId(self):
        return self.student_id

    @property
    def isAdmin(self):
        return self.is_admin

    @property
    def createTime(self):
        return self.create_time

    @property
    def updateTime(self):
        return self.update_time

    @property
    def is_admin_user(self) -> bool:
        return int(self.is_admin or 0) == 1

    @property
    def role_name(self) -> str:
        return "Administrator" if self.is_admin_user else "Regular User"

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
