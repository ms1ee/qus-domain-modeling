"""Login session management. Holds the currently logged-in user."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (bool success, str message)."""
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        if password is None or str(password) == "":
            return False, "Password cannot be empty."
        sid = str(student_id).strip()
        user = user_service.get_user_by_id(sid)
        if user is None or user.password != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", user.studentId, "login success")
        role = "administrator" if user.is_admin else "regular user"
        return True, f"Welcome, {user.name}! You are logged in as {role}."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.studentId, "logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_admin

    def current_student_id(self):
        return self.current_user.studentId if self.current_user is not None else "anonymous"


auth_service = AuthService()
