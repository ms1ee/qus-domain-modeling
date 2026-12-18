"""User domain model."""
from dataclasses import dataclass


@dataclass
class User:
    studentId: str
    name: str
    password: str
    isAdmin: int = 0
    tel: str | None = None
    createTime: str | None = None
    updateTime: str | None = None

    @property
    def is_admin(self):
        return int(self.isAdmin or 0) == 1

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
