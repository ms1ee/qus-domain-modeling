"""Login, logout and current session state."""
from models.user import User
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        student_id = clean_text(student_id)
        if not student_id or password is None or password == "":
            return False, "Student ID and password are required."
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        if not rows:
            log_operation("login", student_id, "failed: unknown account")
            return False, "Invalid student ID or password."
        user = User.from_row(rows[0])
        if user.passwordHash != encryptor.md5_hash(password):
            log_operation("login", student_id, "failed: wrong password")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", student_id, "success")
        role = "administrator" if user.is_admin else "regular user"
        return True, f"Welcome, {user.name}! You are logged in as {role}."

    def logout(self) -> None:
        if self.current_user is not None:
            log_operation("logout", self.current_user.studentId, "logged out")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_admin


auth_service = AuthService()
