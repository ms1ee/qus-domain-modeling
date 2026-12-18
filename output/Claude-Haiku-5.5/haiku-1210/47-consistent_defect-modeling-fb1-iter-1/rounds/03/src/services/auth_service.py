"""Login session management."""
from services.user_service import user_service
from utils.database import DB_ERROR_MESSAGE, safe_db
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    @safe_db(lambda: (False, DB_ERROR_MESSAGE))
    def login(self, student_id, password):
        ok, _ = validator.validate_student_id(student_id)
        if not ok:
            return False, "Invalid student ID or password."
        sid = str(student_id).strip()
        user = user_service.get_user_by_id(sid)
        if user is None or user["Password"] != encryptor.md5_hash(password or ""):
            log_operation("LOGIN_FAILED", sid, "Failed login attempt")
            return False, "Invalid student ID or password."
        self.current_user = {k: v for k, v in user.items() if k != "Password"}
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", sid, f"Logged in as {role}")
        return True, f"Welcome, {user['Name']}! You are logged in as a {role}."

    def logout(self):
        if self.current_user:
            log_operation("LOGOUT", self.current_user["StudentId"], "User logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return bool(self.current_user) and int(self.current_user.get("IsAdmin") or 0) == 1


auth_service = AuthService()
