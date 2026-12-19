"""Authentication: login, logout and current session state."""

from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator, clean_text


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        student_id = clean_text(student_id)
        ok, err = validator.validate_student_id(student_id)
        if not ok:
            return False, err
        if password is None or not str(password).strip():
            return False, "Password cannot be empty."

        rows = db_manager.execute_query(
            'SELECT * FROM "user" WHERE StudentId = ?', (student_id,)
        )
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", student_id, "invalid credentials")
            return False, "Invalid student ID or password."

        user = {k: v for k, v in rows[0].items() if k != "Password"}
        self.current_user = user
        log_operation("LOGIN", student_id, f"role={'admin' if self.is_admin() else 'user'}")
        return True, f"Login successful. Welcome, {user['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.get("StudentId"), "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1


auth_service = AuthService()
