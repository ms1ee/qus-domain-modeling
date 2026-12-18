"""User domain model (row of the user table)."""


class User:
    """A library user, either a regular user or an administrator."""

    def __init__(self, student_id, name, password, is_admin=0, tel=None,
                 create_time=None, update_time=None):
        self.student_id = student_id
        self.name = name
        self.password = password  # MD5 hash, never plaintext
        self.is_admin = int(is_admin or 0)
        self.tel = tel
        self.create_time = create_time
        self.update_time = update_time

    @classmethod
    def from_row(cls, row):
        if not row:
            return None
        return cls(
            student_id=row.get("StudentId"),
            name=row.get("Name"),
            password=row.get("Password"),
            is_admin=row.get("IsAdmin") or 0,
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    @property
    def is_admin_user(self):
        return self.is_admin == 1

    def to_dict(self):
        """Public representation (the password hash is intentionally excluded)."""
        return {
            "StudentId": self.student_id,
            "Name": self.name,
            "IsAdmin": self.is_admin,
            "tel": self.tel,
            "CreateTime": self.create_time,
            "UpdateTime": self.update_time,
        }

    def __repr__(self):
        return f"User(student_id={self.student_id!r}, name={self.name!r}, is_admin={self.is_admin})"
