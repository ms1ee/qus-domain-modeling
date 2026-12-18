"""Authentication and session state of the logged-in user."""

import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation, set_current_operator


class AuthService:
    def __init__(self):
        self.current_user = None

    @staticmethod
    def _public_view(user):
        return {key: value for key, value in user.items() if key != "Password"}

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        if not sid or not password:
            log_operation("login_failed", sid or "unknown", "missing credentials")
            return False, "Student ID and password are required."
        user = user_service.get_user_by_id(sid)
        if user is None or not hmac.compare_digest(user["Password"], encryptor.md5_hash(password)):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = self._public_view(user)
        set_current_operator(sid)
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("login", sid, f"login success as {role}")
        return True, f"Login successful. Welcome, {user['Name']} ({role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "logged out")
        self.current_user = None
        set_current_operator("anonymous")

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user else None

    def refresh_current_user(self):
        if self.current_user is None:
            return
        user = user_service.get_user_by_id(self.current_user["StudentId"])
        if user is None:
            self.logout()
        else:
            self.current_user = self._public_view(user)


auth_service = AuthService()
