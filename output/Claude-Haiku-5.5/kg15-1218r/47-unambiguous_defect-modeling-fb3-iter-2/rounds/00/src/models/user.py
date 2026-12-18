"""User entity."""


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

    @property
    def is_admin_user(self):
        return bool(self.is_admin)

    @property
    def role_name(self):
        return "Administrator" if self.is_admin_user else "Regular User"

    @classmethod
    def from_row(cls, row):
        return cls(row.get("StudentId"), row.get("Name"), row.get("Password"),
                   row.get("IsAdmin") or 0, row.get("tel"),
                   row.get("CreateTime"), row.get("UpdateTime"))

    def to_dict(self):
        """Public representation without the password hash."""
        return {
            "StudentId": self.student_id,
            "Name": self.name,
            "IsAdmin": self.is_admin,
            "tel": self.tel,
            "CreateTime": self.create_time,
        }
