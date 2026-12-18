"""Authentication: login, logout and the current session."""
from services.user_service import user_service
from utils.database import DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Keeps track of the logged-in user (``current_user`` is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (success, message)."""
        sid = "" if student_id is None else str(student_id).strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        try:
            row = user_service.get_user_row(sid)
        except DatabaseError as exc:
            return False, str(exc)
        if row is None or row["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user_service.sanitize(row)
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", sid, f"login successful as {role}")
        return True, f"Login successful. Welcome, {row['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user else None

    def current_operator(self):
        return self.current_student_id() or "anonymous"

    def refresh(self):
        """Reload the current user's record from the database (logs out if it was deleted)."""
        if self.current_user is None:
            return
        self.current_user = user_service.get_user_by_id(self.current_user["StudentId"])


auth_service = AuthService()
