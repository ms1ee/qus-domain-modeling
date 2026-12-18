"""User domain object."""
from dataclasses import dataclass, field


@dataclass
class User:
    student_id: str
    name: str
    password: str = field(default="", repr=False)
    is_admin: int = 0
    tel: str | None = None
    create_time: str | None = None
    update_time: str | None = None

    @property
    def is_administrator(self) -> bool:
        return int(self.is_admin or 0) == 1

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=str(row.get("StudentId") or ""),
            name=str(row.get("Name") or ""),
            password=str(row.get("Password") or ""),
            is_admin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
