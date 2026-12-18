"""Login, logout and role checks."""

from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Keeps track of the logged-in user."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (bool success, str message)."""
        sid = str(student_id or "").strip()
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        if not password:
            return False, "Password cannot be empty."
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?",
            (sid,),
        )
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        user = rows[0]
        self.current_user = {
            "StudentId": user["StudentId"],
            "Name": user["Name"],
            "IsAdmin": int(user["IsAdmin"] or 0),
            "tel": user["tel"],
        }
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("login", sid, f"success as {role}")
        return True, f"Welcome, {user['Name']}! You are logged in as {role}."

    def logout(self):
        """Log out the current user."""
        if self.current_user:
            log_operation("logout", self.current_user["StudentId"], "logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return bool(self.current_user) and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user else None


auth_service = AuthService()
