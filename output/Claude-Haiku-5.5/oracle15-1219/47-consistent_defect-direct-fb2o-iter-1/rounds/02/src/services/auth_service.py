"""Login, logout and session state."""
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (bool success, str message)."""
        sid = validator.clean(student_id)
        if not validator.validate_student_id(sid)[0] or not password:
            return False, "Invalid student ID or password."
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            return False, str(exc)
        if not rows:
            log_operation("LOGIN_FAILED", sid, "unknown student ID")
            return False, "Invalid student ID or password."
        row = rows[0]
        if row["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "wrong password")
            return False, "Invalid student ID or password."
        user = {k: v for k, v in row.items() if k != "Password"}
        user["IsAdmin"] = int(user.get("IsAdmin") or 0)
        self.current_user = user
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", sid, f"login success ({role})")
        return True, f"Welcome, {user['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.get("IsAdmin") == 1

    def actor(self):
        """Student ID of the logged-in user, or 'system' when nobody is logged in."""
        return self.current_user["StudentId"] if self.current_user else "system"


auth_service = AuthService()
