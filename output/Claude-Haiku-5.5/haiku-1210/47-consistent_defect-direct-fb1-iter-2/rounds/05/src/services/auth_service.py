"""Authentication: login, logout and role checks for the logged-in user."""
import hmac

from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Keeps track of the currently logged-in user."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (bool success, str message)."""
        student_id = (student_id or "").strip()
        if not student_id or not password:
            return False, "Student ID and password are required."
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError as exc:
            return False, str(exc)
        if not rows:
            log_operation("LOGIN_FAILED", student_id, "unknown student ID")
            return False, "Invalid student ID or password."
        user = rows[0]
        if not hmac.compare_digest(user["Password"], encryptor.md5_hash(password)):
            log_operation("LOGIN_FAILED", student_id, "wrong password")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", student_id, f"login success ({role})")
        return True, f"Login successful. Welcome, {user['Name']}!"

    def logout(self):
        """Log out the current user."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1


auth_service = AuthService()
