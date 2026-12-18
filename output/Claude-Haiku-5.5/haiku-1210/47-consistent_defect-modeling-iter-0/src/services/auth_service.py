"""Login, logout and the currently logged-in user."""
from __future__ import annotations

import hmac

from models.user import User
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Holds the session state of the command-line application."""

    def __init__(self) -> None:
        self.current_user: User | None = None

    def login(self, student_id: str, password: str) -> tuple[bool, str]:
        sid = (student_id or "").strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        user = user_service.get_user_by_id(sid)
        if user is None or not hmac.compare_digest(user.password, encryptor.md5_hash(password)):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", sid, f"login success, role={user.role_name}")
        return True, f"Welcome, {user.name}!"

    def logout(self) -> None:
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.studentId, "logout")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_admin

    def operator_id(self) -> str:
        return self.current_user.studentId if self.current_user else "system"


auth_service = AuthService()
