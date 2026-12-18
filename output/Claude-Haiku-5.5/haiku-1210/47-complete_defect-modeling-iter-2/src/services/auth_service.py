"""Authentication: login verification and the currently logged-in user."""
from typing import Optional

from models.entities import User
from services.user_service import UserService
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Keeps track of the logged-in user in `current_user` (None when logged out)."""

    def __init__(self):
        self.current_user: Optional[User] = None
        self._users = UserService()

    def login(self, student_id, password):
        """Verify credentials against the MD5 hash stored in the database. Returns (success, message)."""
        sid = (student_id or "").strip()
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        if not password:
            return False, "Password cannot be empty."
        user = self._users.get_user_by_id(sid)
        if user is None or user.password != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", user, "success")
        role = "administrator" if user.is_admin else "regular user"
        return True, f"Welcome, {user.name}! You are logged in as {role}."

    def logout(self):
        """Log out the current user."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user, "session ended")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_admin


auth_service = AuthService()
