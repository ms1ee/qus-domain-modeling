"""Authentication: login, logout and the current session."""

from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Holds the logged-in user. ``current_user`` is None when logged out."""

    def __init__(self):
        self.current_user = None

    @staticmethod
    def _to_session(row):
        return {
            "StudentId": row["StudentId"],
            "Name": row["Name"],
            "IsAdmin": int(row["IsAdmin"] or 0),
            "tel": row["tel"],
        }

    def login(self, student_id, password):
        """Authenticate a user. Returns ``(bool success, str message)``."""
        student_id = "" if student_id is None else str(student_id).strip()
        generic = "Invalid student ID or password."
        if not student_id or not password:
            return False, generic
        valid, _ = validator.validate_student_id(student_id)
        if not valid:
            return False, generic
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?",
                (student_id,),
            )
        except DatabaseError:
            return False, "Login is temporarily unavailable due to a database error."
        if not rows:
            log_operation("login_failed", student_id, "unknown student ID")
            return False, generic
        row = rows[0]
        if row["Password"] != encryptor.md5_hash(password):
            log_operation("login_failed", student_id, "wrong password")
            return False, generic
        self.current_user = self._to_session(row)
        log_operation("login", student_id, "login successful")
        return True, f"Welcome, {row['Name']}!"

    def logout(self):
        """End the current session."""
        if self.current_user:
            log_operation("logout", self.current_user["StudentId"], "logged out")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and int(self.current_user.get("IsAdmin", 0)) == 1

    def operator_id(self) -> str:
        """Student ID of the logged-in operator, or 'system' when nobody is logged in."""
        return self.current_user["StudentId"] if self.current_user else "system"

    def refresh_current_user(self) -> bool:
        """Reload the session from the database (e.g. after a role change)."""
        if not self.current_user:
            return False
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?",
                (self.current_user["StudentId"],),
            )
        except DatabaseError:
            return False
        if not rows:
            self.current_user = None
            return False
        self.current_user = self._to_session(rows[0])
        return True


auth_service = AuthService()
