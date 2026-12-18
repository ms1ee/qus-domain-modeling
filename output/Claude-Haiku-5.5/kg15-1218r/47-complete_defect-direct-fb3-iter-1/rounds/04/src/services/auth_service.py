"""Authentication: login, logout and the currently logged-in user."""
from services.user_service import user_service
from utils.database import DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Keeps track of the logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (bool success, str message)."""
        sid = "" if student_id is None else str(student_id).strip()
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        ok, error = validator.validate_password(password)
        if not ok:
            return False, error
        try:
            user = user_service.get_user_by_id(sid)
        except DatabaseError:
            return False, "Login failed due to a database error. Please try again later."
        if user is None or user.Password != encryptor.md5_hash(password):
            log_operation("login", sid, "failed: invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("login", sid, f"success as {role}")
        return True, f"Login successful. Welcome, {user.Name}! Role: {role}."

    def logout(self):
        """Log out the current user."""
        if self.current_user is not None:
            log_operation("logout", self.current_user.StudentId, "logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return bool(self.current_user is not None and int(self.current_user.IsAdmin or 0) == 1)

    def current_student_id(self):
        return self.current_user.StudentId if self.current_user is not None else "guest"


auth_service = AuthService()
