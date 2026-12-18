"""User domain model (table `user`)."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    studentId: Optional[str] = None
    name: Optional[str] = None
    password: Optional[str] = None
    isAdmin: int = 0
    tel: Optional[str] = None
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

    @property
    def is_admin(self):
        return int(self.isAdmin or 0) == 1

    @property
    def role_name(self):
        return "Administrator" if self.is_admin else "Regular User"

    @classmethod
    def from_row(cls, row):
        return cls(
            studentId=row.get("StudentId"),
            name=row.get("Name"),
            password=row.get("Password"),
            isAdmin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )
