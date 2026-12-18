"""User model."""


class User:
    """A library user account."""

    def __init__(self, student_id, name, password, is_admin=False, tel=None,
                 create_time=None, update_time=None):
        self.student_id = student_id
        self.name = name
        self.password = password
        self.is_admin = bool(is_admin)
        self.tel = tel
        self.create_time = create_time
        self.update_time = update_time

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row.get("StudentId"),
            name=row.get("Name"),
            password=row.get("Password"),
            is_admin=bool(row.get("IsAdmin")),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    @property
    def role(self):
        return "Administrator" if self.is_admin else "Regular User"

    def __repr__(self):
        return f"User(student_id={self.student_id!r}, name={self.name!r}, role={self.role!r})"
