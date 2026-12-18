"""User domain model."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    studentId: str
    name: str
    passwordHash: str
    isAdmin: int = 0
    tel: Optional[str] = None
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

    @property
    def is_admin(self) -> bool:
        return int(self.isAdmin or 0) == 1

    @classmethod
    def from_row(cls, row: dict) -> "User":
        return cls(
            studentId=row.get("StudentId"),
            name=row.get("Name"),
            passwordHash=row.get("Password"),
            isAdmin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )
