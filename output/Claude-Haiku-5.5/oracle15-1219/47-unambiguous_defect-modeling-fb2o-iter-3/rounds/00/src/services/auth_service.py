"""Authentication service: login, logout and the currently logged-in user."""

from typing import Optional, Tuple

from models.user import User
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Keeps the logged-in user and verifies credentials against MD5 hashes."""

    def __init__(self):
        self.current_user: Optional[User] = None

    def login(self, student_id, password) -> Tuple[bool, str]:
        sid = "" if student_id is None else str(student_id).strip()
        valid, _ = validator.validate_student_id(sid)
        if not valid:
            log_operation("LOGIN_FAILED", sid or "unknown", "malformed student ID")
            return False, "Invalid student ID or password."
        user = user_service.get_user_by_id(sid)
        password_hash = encryptor.md5_hash("" if password is None else str(password))
        if user is None or user.password != password_hash:
            log_operation("LOGIN_FAILED", sid, "credential mismatch")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", sid, "login successful")
        role = "administrator" if user.is_administrator else "regular user"
        return True, f"Welcome, {user.name}! You are logged in as {role}."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "logout")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_administrator


auth_service = AuthService()
