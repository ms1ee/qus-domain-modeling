"""User domain model."""


class User:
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
        return cls(
            row.get("StudentId"),
            row.get("Name"),
            row.get("Password"),
            row.get("IsAdmin") or 0,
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

    def to_dict(self):
        """Serializable representation without the password hash."""
        return {
            "student_id": self.student_id,
            "name": self.name,
            "is_admin": self.is_admin,
            "tel": self.tel,
            "create_time": self.create_time,
        }
