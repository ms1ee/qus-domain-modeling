"""Authentication service: login, logout and current session state."""

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None
        self.session_ended = False

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        ok, err = validator.validate_student_id(student_id)
        if not ok:
            return False, err
        if password is None or str(password) == "":
            return False, "Password cannot be empty."
        key = str(student_id).strip()
        user = user_service.get_user_by_id(key)
        if user is None or user.password != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", key, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        self.session_ended = False
        log_operation("LOGIN", user.student_id, f"role={user.role_name}")
        return True, f"Welcome, {user.name}! Logged in as {user.role_name}."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None
        self.session_ended = True

    def check_session(self, student_id):
        """Verify that the caller is an authenticated session acting on its own account.

        After an explicit logout, the first protected request is refused and the
        logged-out marker is then cleared, so it cannot block unrelated later requests.
        Returns (True, '') when allowed, otherwise (False, message).
        """
        key = "" if student_id is None else str(student_id).strip()
        if self.current_user is None and self.session_ended:
            self.session_ended = False
            return False, "Authentication required: please log in before performing this operation."
        if self.current_user is not None and self.current_user.student_id != key:
            return False, "Authentication failed: you can only use your own logged-in account."
        return True, ""

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and bool(self.current_user.is_admin)

    def current_student_id(self):
        return self.current_user.student_id if self.current_user else None


auth_service = AuthService()
