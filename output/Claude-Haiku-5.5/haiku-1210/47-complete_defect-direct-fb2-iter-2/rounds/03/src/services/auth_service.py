"""Authentication and session management."""
import hmac

from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        # Imported lazily so that user_service may import this module without a cycle.
        from services.user_service import user_service

        sid = "" if student_id is None else str(student_id).strip()
        ok, _ = validator.validate_student_id(sid)
        ok_pw, _ = validator.validate_password(password)
        if not ok or not ok_pw:
            return False, "Invalid student ID or password."

        record = user_service.get_user_credentials(sid)
        if record is None or not hmac.compare_digest(record["Password"], encryptor.md5_hash(password)):
            log_operation("LOGIN_FAILED", sid, "authentication failed")
            return False, "Invalid student ID or password."

        self.current_user = {key: value for key, value in record.items() if key != "Password"}
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", sid, f"role={role}")
        return True, f"Welcome, {record['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.get("StudentId"), "session ended")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return bool(self.current_user) and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self) -> str:
        return self.current_user["StudentId"] if self.current_user else "anonymous"


auth_service = AuthService()
