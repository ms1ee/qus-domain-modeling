"""Authentication service: login and logout of the current session."""
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Validate credentials. Returns (bool success, str message)."""
        sid = "" if student_id is None else str(student_id).strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Login is temporarily unavailable due to a database error."
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "Invalid student ID or password")
            return False, "Invalid student ID or password."
        user = rows[0]
        user.pop("Password", None)
        self.current_user = user
        role = "administrator" if user.get("IsAdmin") == 1 else "regular user"
        log_operation("LOGIN", sid, f"Login successful ({role})")
        return True, f"Login successful. Welcome, {user['Name']}!"

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "Logged out")
        self.current_user = None

    def is_admin(self):
        return self.current_user is not None and self.current_user.get("IsAdmin") == 1

    def actor_id(self):
        """Return the logged-in student ID, or 'system' when nobody is logged in."""
        return self.current_user["StudentId"] if self.current_user else "system"


auth_service = AuthService()
