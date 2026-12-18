"""Authentication: login, logout, session state and password changes."""
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _text(value):
    return "" if value is None else str(value).strip()


class AuthService:
    def __init__(self):
        self.current_user = None

    def operator_id(self):
        """Student ID of the logged-in user, or 'system' when nobody is logged in."""
        return self.current_user["StudentId"] if self.current_user else "system"

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user["IsAdmin"] or 0) == 1

    def login(self, student_id, password):
        """Authenticate a user. Returns (bool success, str message)."""
        sid = _text(student_id)
        pwd = "" if password is None else str(password)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        if not pwd:
            return False, "Password cannot be empty."

        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        if not rows or rows[0]["Password"] != encryptor.md5_hash(pwd):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."

        self.current_user = rows[0]
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", sid, f"role={role}")
        return True, f"Login successful! Welcome, {rows[0]['Name']} ({role})."

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "session ended")
        self.current_user = None

    def refresh_current_user(self):
        if self.current_user is None:
            return
        rows = db_manager.execute_query(
            "SELECT * FROM user WHERE StudentId = ?", (self.current_user["StudentId"],)
        )
        if rows:
            self.current_user = rows[0]

    def change_password(self, old_password, new_password):
        """Change the logged-in user's password. Returns (bool, str)."""
        if self.current_user is None:
            return False, "Please log in first."
        if encryptor.md5_hash(old_password or "") != self.current_user["Password"]:
            return False, "Current password is incorrect."
        ok, error = validator.validate_password(new_password)
        if not ok:
            return False, error
        sid = self.current_user["StudentId"]
        updated = db_manager.execute_update(
            "UPDATE user SET Password = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (encryptor.md5_hash(new_password), sid),
        )
        if not updated:
            return False, "Could not change the password due to a database error."
        self.refresh_current_user()
        log_operation("PASSWORD_CHANGE", sid, "password changed")
        return True, "Password changed successfully."


auth_service = AuthService()
