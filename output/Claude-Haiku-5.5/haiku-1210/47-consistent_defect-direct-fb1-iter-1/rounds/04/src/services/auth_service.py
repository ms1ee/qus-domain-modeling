"""Authentication and session management."""
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Holds the logged-in user and verifies credentials."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (success, message)."""
        if not student_id or not password:
            return False, "Student ID and password are required."
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?",
                (student_id,),
            )
        except DatabaseError as exc:
            return False, str(exc)
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("login_failed", student_id, "Invalid student ID or password")
            return False, "Invalid student ID or password."
        user = dict(rows[0])
        user.pop("Password", None)
        user["IsAdmin"] = int(user.get("IsAdmin") or 0)
        self.current_user = user
        role = "administrator" if user["IsAdmin"] else "regular user"
        log_operation("login", user["StudentId"], f"Logged in as {role}")
        return True, f"Welcome, {user['Name']}!"

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "Logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and bool(self.current_user.get("IsAdmin"))

    def actor_id(self):
        """Identifier of the current actor for audit logs."""
        return self.current_user["StudentId"] if self.current_user else "anonymous"


auth_service = AuthService()
