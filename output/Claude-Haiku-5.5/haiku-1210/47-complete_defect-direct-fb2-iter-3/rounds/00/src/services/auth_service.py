"""Authentication service: login/logout and current session state."""
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        sid = "" if student_id is None else str(student_id).strip()
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        if not password:
            return False, "Password cannot be empty."
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Login is unavailable because of a database error."
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        user = dict(rows[0])
        user.pop("Password", None)
        self.current_user = user
        log_operation("login", sid, "success")
        role = "administrator" if self.is_admin() else "regular user"
        return True, f"Login successful. Welcome, {user['Name']} ({role})."

    def logout(self):
        """Clear the current session."""
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "logged out")
        self.current_user = None
        return True

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user else None


auth_service = AuthService()
