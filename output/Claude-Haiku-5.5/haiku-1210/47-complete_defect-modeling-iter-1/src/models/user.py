"""User domain model."""

ROLE_ADMIN = "Administrator"
ROLE_USER = "Regular User"


class User:
    """Represents one row of the user table."""

    def __init__(self, student_id, name, password, is_admin=0, tel=None,
                 create_time=None, update_time=None):
        self.student_id = student_id
        self.name = name
        self.password = password
        self.is_admin = int(is_admin or 0)
        self.tel = tel
        self.create_time = create_time
        self.update_time = update_time

    @property
    def is_administrator(self):
        return self.is_admin == 1

    @property
    def role_name(self):
        return ROLE_ADMIN if self.is_administrator else ROLE_USER

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row.get("StudentId"),
            name=row.get("Name"),
            password=row.get("Password"),
            is_admin=row.get("IsAdmin"),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    def to_export_dict(self):
        """Export representation. The password hash is intentionally excluded."""
        return {
            "student_id": self.student_id,
            "name": self.name,
            "is_admin": self.is_admin,
            "tel": self.tel,
            "create_time": self.create_time,
            "update_time": self.update_time,
        }
