"""Authentication and session management."""
import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None  # dict of the logged-in user, or None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        ok, _ = validator.validate_student_id(student_id)
        if not ok or not password:
            return False, "Invalid student ID or password."
        sid = str(student_id).strip()
        cred = user_service.get_credentials(sid)
        if cred is None or not hmac.compare_digest(
                str(cred["Password"]), encryptor.md5_hash(password)):
            log_operation("login failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = {k: cred[k] for k in ("StudentId", "Name", "IsAdmin", "tel")}
        log_operation("login", sid, "success")
        role = "administrator" if self.is_admin() else "regular user"
        return True, f"Login successful. Welcome, {cred['Name']} ({role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.get("StudentId"), "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user else None


auth_service = AuthService()
