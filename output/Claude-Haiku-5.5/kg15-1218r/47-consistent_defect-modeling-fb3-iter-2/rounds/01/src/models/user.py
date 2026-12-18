"""User domain model (table: user)."""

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
    def is_admin(self) -> bool:
        return bool(self.isAdmin)

    @classmethod
    def from_row(cls, row) -> "User":
        return cls(
            studentId=row.get("StudentId") or "",
            name=row.get("Name") or "",
            password=row.get("Password") or "",
            isAdmin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )
