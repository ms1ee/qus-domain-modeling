"""Authentication service: login, logout and current session."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (bool success, str message)."""
        sid = "" if student_id is None else str(student_id).strip()
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        user = user_service.get_user_by_id(sid)
        if user is None or user["Password"] != encryptor.md5_hash(password or ""):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", sid, "login successful")
        role = "administrator" if user["IsAdmin"] else "regular user"
        return True, f"Welcome, {user['Name']}! You are logged in as {role}."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return bool(self.current_user and self.current_user["IsAdmin"])


auth_service = AuthService()
