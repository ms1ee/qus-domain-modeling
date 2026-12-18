"""Authentication and session management."""
import hmac

from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Holds the logged-in session. current_user is None when logged out."""

    def __init__(self):
        self.current_user = None

    @staticmethod
    def _public(row):
        return {key: value for key, value in row.items() if key != "Password"}

    def login(self, student_id, password):
        """Verify credentials against the MD5 hash stored in the database."""
        sid = (student_id or "").strip()
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        if not password:
            return False, "Password cannot be empty."
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        if not rows or not hmac.compare_digest(rows[0]["Password"], encryptor.md5_hash(password)):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = self._public(rows[0])
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("login", sid, f"logged in as {role}")
        return True, f"Welcome, {rows[0]['Name']}! You are logged in as {role}."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def operator_id(self):
        """Student ID of the logged-in user, or 'system' when nobody is logged in."""
        return self.current_user["StudentId"] if self.current_user else "system"

    def refresh_current_user(self):
        """Reload the session user from the database (e.g. after a privilege change)."""
        if self.current_user is None:
            return
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?",
                                        (self.current_user["StudentId"],))
        if rows:
            self.current_user = self._public(rows[0])
        else:
            self.logout()


auth_service = AuthService()
