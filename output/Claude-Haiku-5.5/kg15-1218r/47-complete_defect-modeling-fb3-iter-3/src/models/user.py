"""User domain model (row of the ``user`` table)."""


class User:
    """Represents a library user or administrator."""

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
        return "Administrator" if self.is_administrator else "Regular user"

    @classmethod
    def from_row(cls, row):
        if not row:
            return None
        return cls(
            student_id=row.get("StudentId"),
            name=row.get("Name"),
            password=row.get("Password"),
            is_admin=row.get("IsAdmin", 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    def to_export_dict(self):
        """Dictionary for export. The password hash is intentionally excluded."""
        return {
            "StudentId": self.student_id,
            "Name": self.name,
            "IsAdmin": self.is_admin,
            "tel": self.tel or "",
            "CreateTime": self.create_time,
            "UpdateTime": self.update_time,
        }
