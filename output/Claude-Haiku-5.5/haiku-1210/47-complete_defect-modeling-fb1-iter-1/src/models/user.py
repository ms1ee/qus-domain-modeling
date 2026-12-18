"""User domain model."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    student_id: str
    name: str
    password: Optional[str] = None
    is_admin: int = 0
    tel: Optional[str] = None
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row.get("StudentId"),
            name=row.get("Name"),
            password=row.get("Password"),
            is_admin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    @property
    def role_name(self):
        return "Administrator" if self.is_admin == 1 else "Regular user"

    # camelCase aliases matching the domain model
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
