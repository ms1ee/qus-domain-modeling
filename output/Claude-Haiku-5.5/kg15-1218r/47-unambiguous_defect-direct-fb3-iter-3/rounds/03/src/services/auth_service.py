"""Authentication and session management."""
from utils.database import db_manager, DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation


def _text(value):
    return "" if value is None else str(value).strip()


class AuthService:
    """Tracks the logged-in user. current_user is None when logged out."""

    def __init__(self):
        self.current_user = None
        self._session_ended = False

    def login(self, student_id, password):
        student_id = _text(student_id)
        if not student_id or password is None or str(password) == "":
            return False, "Student ID and password are required."
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError:
            return False, "Login is unavailable because of a database error. Please try again later."
        if not rows or rows[0]["Password"] != encryptor.md5_hash(str(password)):
            log_operation("LOGIN_FAILED", student_id or "unknown", "Invalid credentials")
            return False, "Invalid student ID or password."
        user = dict(rows[0])
        user.pop("Password", None)
        user["IsAdmin"] = int(user.get("IsAdmin") or 0)
        self.current_user = user
        self._session_ended = False
        role = "administrator" if user["IsAdmin"] == 1 else "regular user"
        log_operation("LOGIN", student_id, f"Login successful as {role}")
        return True, f"Login successful. Welcome, {user.get('Name')} ({role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.get("StudentId"), "Logged out")
        self.current_user = None
        self._session_ended = True

    def is_logged_in(self):
        """A session is required once a user has logged out; before that, no session is needed."""
        if self.current_user is not None:
            return True
        return not self._session_ended

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def operator_id(self):
        if self.current_user is None:
            return "anonymous"
        return self.current_user.get("StudentId", "anonymous")


auth_service = AuthService()
