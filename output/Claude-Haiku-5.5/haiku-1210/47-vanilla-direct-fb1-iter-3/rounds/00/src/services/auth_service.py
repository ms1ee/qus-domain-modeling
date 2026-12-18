"""Login session management and permission helpers."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Holds the currently logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials against the MD5 hash stored in the database. Returns (bool, message)."""
        sid = "" if student_id is None else str(student_id).strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        user = user_service.get_user_by_id(sid)
        if user is None or user.get("Password") != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = {key: value for key, value in user.items() if key != "Password"}
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", sid, f"logged in as {role}")
        return True, f"Welcome, {user['Name']}!"

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_student_id(), "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user is not None else None

    def can_act_for(self, student_id):
        """Administrators may act for any user; regular users only for themselves."""
        if self.current_user is None:
            return False
        if self.is_admin():
            return True
        return str(student_id).strip() == self.current_user["StudentId"]


auth_service = AuthService()
