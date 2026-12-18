"""Authentication: login, logout and the current session."""
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None
        # True once a session has been ended by logout(); borrowing then requires a new login.
        self.session_ended = False

    def login(self, student_id, password):
        """Verify credentials against the MD5 hash stored in the database."""
        from services.user_service import user_service  # lazy import avoids a cycle
        sid = str(student_id or "").strip()
        ok, _ = validator.validate_student_id(sid)
        if not ok:
            return False, "Invalid student ID or password."
        user = user_service.get_user_by_id(sid)
        if user is None or user.password != encryptor.md5_hash(password or ""):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        self.session_ended = False
        log_operation("LOGIN", user.student_id, f"role={user.role_name}")
        return True, f"Welcome, {user.name}! ({user.role_name})"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None
        self.session_ended = True

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_admin_user

    def current_student_id(self):
        return self.current_user.student_id if self.current_user else "anonymous"


auth_service = AuthService()
