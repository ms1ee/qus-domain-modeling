"""User entity."""


class User:
    """A library user account (regular user or administrator)."""

    def __init__(self, student_id, name, password, is_admin=0, tel=None,
                 create_time=None, update_time=None):
        self.student_id = student_id
        self.name = name
        self.password = password
        self.is_admin = int(is_admin or 0)
        self.tel = tel
        self.create_time = create_time
        self.update_time = update_time

    @classmethod
    def from_row(cls, row):
        """Build a User from a database row (sqlite3.Row or dict)."""
        return cls(
            row["StudentId"],
            row["Name"],
            row["Password"],
            row["IsAdmin"],
            row["tel"],
            row["CreateTime"],
            row["UpdateTime"],
        )

    @property
    def is_admin_user(self) -> bool:
        return self.is_admin == 1

    def to_dict(self) -> dict:
        """Public representation (the password hash is never included)."""
        return {
            "StudentId": self.student_id,
            "Name": self.name,
            "IsAdmin": self.is_admin,
            "tel": self.tel or "",
            "CreateTime": self.create_time or "",
            "UpdateTime": self.update_time or "",
        }

    def __repr__(self) -> str:
        return f"User(student_id={self.student_id!r}, name={self.name!r}, is_admin={self.is_admin})"
