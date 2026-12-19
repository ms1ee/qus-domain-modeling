"""Authentication: login, logout and current session state."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (success, message)."""
        sid = (student_id or "").strip()
        valid, message = validator.validate_student_id(sid)
        if not valid:
            return False, message
        valid, message = validator.validate_password(password)
        if not valid:
            return False, message

        record = user_service.get_user_by_id(sid)
        if record is None or record["Password"] != encryptor.md5_hash(password):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."

        session = {key: value for key, value in record.items() if key != "Password"}
        session["IsAdmin"] = int(record.get("IsAdmin") or 0)
        self.current_user = session
        log_operation("login", sid, "success")
        return True, f"Login successful. Welcome, {record['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.get("StudentId"), "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1


auth_service = AuthService()
