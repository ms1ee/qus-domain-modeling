"""User model."""


class User:
    """A library user account. Supports attribute access and database-column key access."""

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

    def to_dict(self):
        return {
            "StudentId": self.student_id,
            "Name": self.name,
            "Password": self.password,
            "IsAdmin": 1 if self.is_admin else 0,
            "tel": self.tel,
            "CreateTime": self.create_time,
            "UpdateTime": self.update_time,
        }

    def __getitem__(self, key):
        return self.to_dict()[key]

    def get(self, key, default=None):
        return self.to_dict().get(key, default)

    @property
    def role(self):
        return "Administrator" if self.is_admin else "Regular User"

    def __repr__(self):
        return f"User(student_id={self.student_id!r}, name={self.name!r}, role={self.role!r})"
