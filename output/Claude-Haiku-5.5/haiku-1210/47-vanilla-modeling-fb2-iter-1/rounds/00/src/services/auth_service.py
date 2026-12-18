"""Authentication: login, logout, and the currently logged-in user."""

import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Holds the logged-in user (``current_user``) and verifies credentials."""

    def __init__(self, users=None):
        self.users = users or user_service
        self.current_user = None

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, f"Invalid input: {message}"
        if not password:
            return False, "Password cannot be empty."
        user = self.users.get_user_by_id(sid)
        if user is None or not hmac.compare_digest(user.password, encryptor.md5_hash(password)):
            log_operation("login failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", sid, f"logged in as {user.role_name}")
        return True, f"Login successful. Welcome, {user.name}! ({user.role_name})"

    def logout(self) -> None:
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "logged out")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_admin


auth_service = AuthService()
