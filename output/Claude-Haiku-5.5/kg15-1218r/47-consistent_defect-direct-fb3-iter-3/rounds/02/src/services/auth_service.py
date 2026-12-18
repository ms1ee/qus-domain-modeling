"""Authentication: login, logout and current session state."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Holds the logged-in user for the current session."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (bool success, str message)."""
        sid = "" if student_id is None else str(student_id).strip()
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        if not password:
            return False, "Password cannot be empty."
        user = user_service.get_user_by_id(sid)
        if user is None or user["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", sid, f"role={role}")
        return True, f"Welcome, {user['Name']}! Logged in as {role}."

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def refresh(self):
        """Reload the current user's record from the database."""
        if self.current_user is not None:
            fresh = user_service.get_user_by_id(self.current_user["StudentId"])
            if fresh is not None:
                self.current_user = fresh
            else:
                self.current_user = None


auth_service = AuthService()


def current_actor():
    """Return the student ID of the logged-in user, or 'system'."""
    if auth_service.current_user is not None:
        return auth_service.current_user["StudentId"]
    return "system"
