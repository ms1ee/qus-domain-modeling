"""Authentication, session management and password changes."""

import hmac

from utils.database import DB_ERROR_MESSAGE, db_manager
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
        if not sid or not password:
            return False, "Student ID and password are required."
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?",
            (sid,),
        )
        if not rows or not hmac.compare_digest(str(rows[0]["Password"]), encryptor.md5_hash(password)):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        user = dict(rows[0])
        user.pop("Password", None)
        user["IsAdmin"] = int(user.get("IsAdmin") or 0)
        self.current_user = user
        log_operation("LOGIN", sid, f"role={self.get_role_name()}")
        return True, f"Login successful. Welcome, {user['Name']}! ({self.get_role_name()})"

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.actor_id(), "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def get_role_name(self):
        if self.current_user is None:
            return "Guest"
        return "Administrator" if self.is_admin() else "Regular User"

    def actor_id(self):
        """Student ID of the logged-in user, used for audit logs."""
        if self.current_user is None:
            return "anonymous"
        return self.current_user["StudentId"]

    def change_password(self, old_password, new_password):
        """Change the logged-in user's password. Returns (bool, str)."""
        if self.current_user is None:
            return False, "You must be logged in to change your password."
        ok, message = validator.validate_password(new_password)
        if not ok:
            return False, message
        sid = self.current_user["StudentId"]
        rows = db_manager.execute_query("SELECT Password FROM user WHERE StudentId = ?", (sid,))
        if not rows or not hmac.compare_digest(str(rows[0]["Password"]), encryptor.md5_hash(old_password or "")):
            return False, "The current password is incorrect."
        rows_changed = db_manager.execute_update(
            "UPDATE user SET Password = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (encryptor.md5_hash(new_password), sid),
        )
        if rows_changed != 1:
            return False, DB_ERROR_MESSAGE
        log_operation("CHANGE_PASSWORD", sid, "password changed")
        return True, "Password changed successfully."


auth_service = AuthService()
