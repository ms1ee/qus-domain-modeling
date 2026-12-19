"""User model: represents a row of the user table."""


class User:
    """A library user (regular user or administrator)."""

    def __init__(self, student_id, name, password, is_admin=0, tel=None, create_time=None, update_time=None):
        self.student_id = str(student_id) if student_id is not None else ""
        self.name = name
        self.password = password  # MD5 hash, never plaintext
        self.is_admin = int(is_admin or 0)
        self.tel = tel
        self.create_time = create_time
        self.update_time = update_time

    @classmethod
    def from_row(cls, row):
        return cls(
            row.get("StudentId"),
            row.get("Name"),
            row.get("Password"),
            row.get("IsAdmin"),
            row.get("tel"),
            row.get("CreateTime"),
            row.get("UpdateTime"),
        )

    @property
    def is_administrator(self):
        return self.is_admin == 1

    @property
    def role_name(self):
        return "Administrator" if self.is_administrator else "Regular User"

    def __repr__(self):
        return f"User(student_id={self.student_id!r}, name={self.name!r}, role={self.role_name!r})"
