"""Authentication: login, logout and the current session state."""
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        if not password:
            return False, "Password cannot be empty."
        student_id = str(student_id).strip()
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin FROM user WHERE StudentId = ?", (student_id,)
            )
        except DatabaseError:
            return False, "Login is unavailable because the database could not be reached."

        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("login failed", student_id, "Invalid student ID or password")
            return False, "Invalid student ID or password."

        user = rows[0]
        user.pop("Password", None)
        self.current_user = user
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("login", student_id, f"Login successful as {role}")
        return True, f"Welcome, {user['Name']}! Logged in as {role}."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "Logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return bool(self.current_user) and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user else None


auth_service = AuthService()
