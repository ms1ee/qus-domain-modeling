"""Authentication: login, logout and current session state."""
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Keeps track of the logged-in user."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (success, message)."""
        sid = "" if student_id is None else str(student_id).strip()
        valid, _ = validator.validate_student_id(sid)
        if not valid:
            return False, "Invalid student ID or password."
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            return False, str(exc)
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        user = rows[0]
        user.pop("Password", None)
        user["IsAdmin"] = int(user["IsAdmin"] or 0)
        self.current_user = user
        log_operation("LOGIN", sid, "login successful")
        role = "administrator" if user["IsAdmin"] == 1 else "user"
        return True, f"Welcome, {user['Name']} ({role})!"

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "logout")
        self.current_user = None

    def is_admin(self):
        return bool(self.current_user and self.current_user.get("IsAdmin") == 1)


auth_service = AuthService()
