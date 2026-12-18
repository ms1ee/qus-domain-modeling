"""Login session management."""
from services.user_service import user_service
from utils.database import DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = (student_id or "").strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        try:
            user = user_service.get_user_by_id(sid)
        except DatabaseError:
            return False, "Login is unavailable right now because of a database error."
        if user is None or user.password != encryptor.md5_hash(password):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.is_admin else "regular user"
        log_operation("login", sid, f"role={role}")
        return True, f"Welcome, {user.name}! Logged in as {role}."

    def logout(self) -> None:
        if self.current_user is not None:
            log_operation("logout", self.current_user.studentId, "logged out")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_admin

    def actor_id(self) -> str:
        return self.current_user.studentId if self.current_user else "anonymous"


auth_service = AuthService()
