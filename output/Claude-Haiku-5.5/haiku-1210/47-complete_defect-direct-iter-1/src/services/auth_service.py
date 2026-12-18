"""Login, logout and session state."""
import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Manages the logged-in session. Role checks are performed by the menus."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        ok, err = validator.validate_student_id(student_id)
        if not ok:
            return False, "Invalid student ID or password."
        ok, err = validator.validate_password(password)
        if not ok:
            return False, err
        sid = str(student_id).strip()
        user = user_service.get_user_by_id(sid)
        expected = user["Password"] if user else ""
        supplied = encryptor.md5_hash(password)
        if user is None or not hmac.compare_digest(expected, supplied):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = {
            "StudentId": user["StudentId"],
            "Name": user["Name"],
            "IsAdmin": int(user["IsAdmin"] or 0),
        }
        log_operation("LOGIN", sid, "login successful")
        role = "administrator" if self.is_admin() else "regular user"
        return True, f"Welcome, {user['Name']}! Logged in as {role}."

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin", 0)) == 1


auth_service = AuthService()
