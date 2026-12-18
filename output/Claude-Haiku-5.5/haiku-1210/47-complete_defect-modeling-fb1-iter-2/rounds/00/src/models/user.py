"""User domain model."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    studentId: str
    name: str
    password: str
    isAdmin: int = 0
    tel: Optional[str] = None
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

    @property
    def is_admin(self):
        return self.isAdmin == 1

    @classmethod
    def from_row(cls, row):
        return cls(
            studentId=row["StudentId"],
            name=row["Name"],
            password=row["Password"],
            isAdmin=int(row["IsAdmin"] or 0),
            tel=row.get("tel"),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )
