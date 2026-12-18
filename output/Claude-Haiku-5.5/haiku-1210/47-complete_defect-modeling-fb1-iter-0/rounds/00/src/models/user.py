"""User entity mapped to the `user` table."""


class User:
    """Represents one row of the user table."""

    def __init__(self, studentId, name, password, isAdmin=0, tel=None, createTime=None, updateTime=None):
        self.studentId = studentId
        self.name = name
        self.password = password
        self.isAdmin = int(isAdmin or 0)
        self.tel = tel
        self.createTime = createTime
        self.updateTime = updateTime

    @classmethod
    def from_row(cls, row):
        return cls(
            studentId=row.get("StudentId"),
            name=row.get("Name"),
            password=row.get("Password"),
            isAdmin=row.get("IsAdmin"),
            tel=row.get("tel"),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )

    @property
    def is_admin(self):
        return self.isAdmin == 1

    @property
    def role(self):
        return "Administrator" if self.is_admin else "Regular User"

    def to_dict(self):
        """Public representation (the password hash is never included)."""
        return {
            "StudentId": self.studentId,
            "Name": self.name,
            "IsAdmin": self.isAdmin,
            "Role": self.role,
            "tel": self.tel,
            "CreateTime": self.createTime,
        }

    def __repr__(self):
        return f"User(studentId={self.studentId!r}, name={self.name!r}, role={self.role!r})"
