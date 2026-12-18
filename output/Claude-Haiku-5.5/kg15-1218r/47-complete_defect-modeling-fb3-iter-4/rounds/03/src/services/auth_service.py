"""Authentication service: login, logout and the current session."""

import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Holds the logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        if password is None or password == "":
            return False, "Password cannot be empty."
        sid = str(student_id).strip()
        user = user_service.get_user_by_id(sid)
        digest = encryptor.md5_hash(password)
        if user is None or not hmac.compare_digest(user.password.encode("utf-8"), digest.encode("utf-8")):
            log_operation("login_failed", sid, "invalid student ID or password")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.is_administrator else "regular user"
        log_operation("login", sid, f"login successful as {role}")
        return True, f"Login successful. Welcome, {user.name}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_administrator


auth_service = AuthService()
