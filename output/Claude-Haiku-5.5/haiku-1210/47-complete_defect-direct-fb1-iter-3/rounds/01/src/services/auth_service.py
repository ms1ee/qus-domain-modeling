"""Login, logout and session state."""
from services.user_service import user_service
from utils.database import DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation


def _clean(value):
    return "" if value is None else str(value).strip()


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = _clean(student_id)
        if not sid or not password:
            return False, "Student ID and password are required."
        try:
            row = user_service.fetch_user(sid, include_password=True)
        except DatabaseError:
            return False, "Login failed due to a database error."
        if row is None or row["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "Invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = {k: v for k, v in row.items() if k != "Password"}
        log_operation("LOGIN", sid, "Login successful")
        return True, f"Login successful. Welcome, {self.current_user['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "Logged out")
        self.current_user = None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1


auth_service = AuthService()
