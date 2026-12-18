"""Authentication: login, logout and the currently logged-in user."""
from config.settings import PASSWORD_MIN_LEN  # noqa: F401 (kept for policy parity)
from models.user import User
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        pwd = "" if password is None else str(password)
        generic = "Invalid student ID or password."
        if not sid or not pwd:
            return False, generic
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        if not rows or rows[0]["Password"] != encryptor.md5_hash(pwd):
            log_operation("LOGIN_FAILED", sid, "bad credentials")
            return False, generic
        self.current_user = User.from_row(rows[0])
        role = "administrator" if self.current_user.is_admin_user else "regular user"
        log_operation("LOGIN", sid, f"role={role}")
        return True, f"Login successful. Welcome, {self.current_user.name} ({role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_admin_user


def current_actor():
    """Student ID of the logged-in user, or 'system'."""
    user = auth_service.current_user
    return user.student_id if user else "system"


auth_service = AuthService()
