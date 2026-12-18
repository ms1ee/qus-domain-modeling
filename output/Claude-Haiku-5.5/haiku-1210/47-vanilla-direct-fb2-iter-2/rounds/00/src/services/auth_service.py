"""Authentication service: login, logout and the currently logged-in user."""
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Holds the logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Check credentials against the MD5 hash stored in the user table."""
        from services.user_service import user_service  # lazy import avoids a cycle

        user = user_service.get_user_by_id(str(student_id))
        if user is None or user["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", str(student_id), "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if int(user["IsAdmin"] or 0) else "regular user"
        log_operation("LOGIN", user["StudentId"], f"logged in as {role}")
        return True, f"Login successful. Welcome, {user['Name']} ({role})."

    def logout(self):
        """Log out the current user."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "logged out")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and bool(int(self.current_user["IsAdmin"] or 0))

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user is not None else None


auth_service = AuthService()
