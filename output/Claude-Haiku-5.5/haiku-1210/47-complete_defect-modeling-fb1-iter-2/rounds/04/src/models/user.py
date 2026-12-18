"""User domain model."""
from dataclasses import dataclass
from typing import Optional

_ALIASES = {
    "StudentId": "studentId",
    "student_id": "studentId",
    "Name": "name",
    "Password": "password",
    "IsAdmin": "isAdmin",
    "is_admin_flag": "isAdmin",
    "Tel": "tel",
    "CreateTime": "createTime",
    "create_time": "createTime",
    "UpdateTime": "updateTime",
    "update_time": "updateTime",
}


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

    def __getattr__(self, name):
        # Only called when normal attribute lookup fails: provide DB-style aliases.
        target = _ALIASES.get(name)
        if target is not None:
            return getattr(self, target)
        raise AttributeError(f"'User' object has no attribute '{name}'")

    def __getitem__(self, key):
        try:
            return getattr(self, key)
        except AttributeError:
            raise KeyError(key)

    def get(self, key, default=None):
        try:
            return getattr(self, key)
        except AttributeError:
            return default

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
