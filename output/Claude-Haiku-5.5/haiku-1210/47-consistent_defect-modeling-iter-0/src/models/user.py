"""User entity."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class User:
    studentId: str
    name: str
    password: str          # MD5 hash, never plaintext
    isAdmin: int           # 0: regular user, 1: administrator
    tel: Optional[str] = None
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

    @property
    def is_admin(self) -> bool:
        return int(self.isAdmin or 0) == 1

    @property
    def role_name(self) -> str:
        return "Administrator" if self.is_admin else "Regular user"

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "User":
        return cls(
            studentId=row["StudentId"],
            name=row["Name"],
            password=row["Password"],
            isAdmin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )

    def to_record(self) -> dict[str, Any]:
        """Export representation (the password hash is intentionally excluded)."""
        return {
            "StudentId": self.studentId,
            "Name": self.name,
            "IsAdmin": self.is_admin_int(),
            "tel": self.tel,
            "CreateTime": self.createTime,
            "UpdateTime": self.updateTime,
        }

    def is_admin_int(self) -> int:
        return 1 if self.is_admin else 0
