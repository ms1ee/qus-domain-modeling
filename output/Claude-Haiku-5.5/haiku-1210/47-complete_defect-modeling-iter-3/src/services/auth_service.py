"""Authentication: login, logout, current session and role checks."""
from models.entities import User
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        sid = "" if student_id is None else str(student_id).strip()
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_password(password)
        if not ok:
            return False, err
        user = user_service.get_user_by_id(sid)
        if user is None or user.password != encryptor.md5_hash(password):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.is_administrator else "regular user"
        log_operation("login", sid, f"role={role}")
        return True, f"Login successful. Welcome, {user.name} ({role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_administrator

    def require_admin(self):
        """Permission check used by administrator-only flows."""
        return self.is_admin()

    def operator_id(self):
        return self.current_user.student_id if self.current_user else "system"

    def change_password(self, old_password, new_password):
        """Change the logged-in user's password. Returns (success, message)."""
        if self.current_user is None:
            return False, "You must be logged in to change the password."
        if self.current_user.password != encryptor.md5_hash(old_password or ""):
            return False, "The current password is incorrect."
        ok, err = validator.validate_password(new_password)
        if not ok:
            return False, err
        ok, msg = user_service.update_user(self.current_user.student_id, password=new_password)
        if ok:
            self.current_user = user_service.get_user_by_id(self.current_user.student_id) or self.current_user
        return ok, msg


auth_service = AuthService()
