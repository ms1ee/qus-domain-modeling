"""User entity."""


class User:
    def __init__(self, student_id, name, password, is_admin=0, tel=None, create_time=None, update_time=None):
        self.student_id = student_id
        self.name = name
        self.password = password
        self.is_admin = int(is_admin or 0)
        self.tel = tel
        self.create_time = create_time
        self.update_time = update_time

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row.get("StudentId"),
            name=row.get("Name"),
            password=row.get("Password"),
            is_admin=row.get("IsAdmin") or 0,
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    def is_administrator(self) -> bool:
        return self.is_admin == 1

    def role_name(self) -> str:
        return "Administrator" if self.is_administrator() else "Regular User"

    def to_dict(self) -> dict:
        """Export-safe representation (never includes the password hash)."""
        return {
            "student_id": self.student_id,
            "name": self.name,
            "is_admin": self.is_admin,
            "tel": self.tel,
            "create_time": self.create_time,
        }

    def __repr__(self):
        return f"User(student_id={self.student_id!r}, name={self.name!r}, is_admin={self.is_admin})"
