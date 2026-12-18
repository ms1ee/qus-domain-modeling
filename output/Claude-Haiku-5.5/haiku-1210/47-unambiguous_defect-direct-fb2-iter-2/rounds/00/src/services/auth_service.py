"""Authentication: login, logout and the current session."""
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Keeps track of the logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (success, message)."""
        sid = "" if student_id is None else str(student_id).strip()
        pwd = "" if password is None else str(password)
        if not sid or not pwd:
            return False, "Student ID and password are required."
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?",
                (sid,),
            )
        except DatabaseError as exc:
            return False, str(exc)
        if not rows or rows[0]["Password"] != encryptor.md5_hash(pwd):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = {k: v for k, v in rows[0].items() if k != "Password"}
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", sid, f"role={role}")
        return True, f"Login successful. Welcome, {self.current_user['Name']} ({role})."

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "session ended")
        self.current_user = None
        return True

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1


auth_service = AuthService()
