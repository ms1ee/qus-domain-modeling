"""Authentication and session management."""

from utils.database import db_manager, DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text


class AuthService:
    """Holds the currently logged-in user (None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (success, message)."""
        sid = clean_text(student_id)
        if not sid or not password:
            return False, "Student ID and password are required."
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime "
                "FROM user WHERE StudentId = ?",
                (sid,),
            )
        except DatabaseError as exc:
            return False, str(exc)
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        user = dict(rows[0])
        user.pop("Password", None)
        self.current_user = user
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", sid, f"role={role}")
        return True, f"Login successful. Welcome, {user['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user else None


auth_service = AuthService()
