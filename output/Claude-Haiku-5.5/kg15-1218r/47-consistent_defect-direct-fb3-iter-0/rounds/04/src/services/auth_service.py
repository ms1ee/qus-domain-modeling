"""Login, logout, permission checks and password changes."""
from utils.database import DB_UNAVAILABLE_MESSAGE, DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Tracks the logged-in user. current_user is a dict (None when logged out)."""

    def __init__(self):
        self.current_user = None

    def actor_id(self):
        """Student ID of the logged-in user, or 'system' when nobody is logged in."""
        if self.current_user:
            return self.current_user.get("StudentId", "system")
        return "system"

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            return False, str(exc)
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("login_failed", sid, "Invalid student ID or password")
            return False, "Invalid student ID or password."
        user = dict(rows[0])
        user.pop("Password", None)
        self.current_user = user
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("login", sid, f"Logged in as {role}")
        return True, f"Welcome, {user['Name']}! You are logged in as a {role}."

    def is_admin(self):
        return bool(self.current_user) and int(self.current_user.get("IsAdmin") or 0) == 1

    def require_admin(self):
        """Permission check used by administrator menus."""
        if self.is_admin():
            return True
        log_operation("permission_denied", self.actor_id(), "Administrator permission required")
        return False

    def logout(self):
        if self.current_user:
            log_operation("logout", self.actor_id(), "Logged out")
        self.current_user = None
        return True

    def change_password(self, old_password, new_password):
        if not self.current_user:
            return False, "You must be logged in to change your password."
        ok, message = validator.validate_password(new_password)
        if not ok:
            return False, message
        sid = self.current_user["StudentId"]
        try:
            rows = db_manager.execute_query("SELECT Password FROM user WHERE StudentId = ?", (sid,))
            if not rows or rows[0]["Password"] != encryptor.md5_hash(old_password or ""):
                return False, "The current password is incorrect."
            db_manager.execute_update(
                "UPDATE user SET Password = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (encryptor.md5_hash(new_password), sid))
        except DatabaseError:
            return False, DB_UNAVAILABLE_MESSAGE
        log_operation("change_password", sid, "Password changed")
        return True, "Password changed successfully."


auth_service = AuthService()
