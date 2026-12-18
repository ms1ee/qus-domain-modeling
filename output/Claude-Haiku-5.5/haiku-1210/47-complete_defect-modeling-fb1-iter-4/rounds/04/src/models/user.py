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
            student_id=row.get("StudentId"),
            name=row.get("Name"),
            password=row.get("Password"),
            is_admin=row.get("IsAdmin") or 0,
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    # Domain-model (camelCase) aliases
    @property
    def studentId(self):
        return self.student_id

    @property
    def isAdmin(self):
        return self.is_admin

    @property
    def createTime(self):
        return self.create_time

    @property
    def updateTime(self):
        return self.update_time

    @property
    def is_admin_user(self):
        return bool(self.is_admin)

    @property
    def role_name(self):
        return "Administrator" if self.is_admin_user else "Regular User"

    def to_dict(self):
        """Serialisable representation without the password hash."""
        return {
            "StudentId": self.student_id,
            "Name": self.name,
            "IsAdmin": self.is_admin,
            "tel": self.tel,
            "CreateTime": self.create_time,
            "UpdateTime": self.update_time,
        }
