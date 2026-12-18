"""Authentication: login, logout and the current session."""
from services.user_service import user_service
from utils.database import DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin", 0)) == 1

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        sid = (student_id or "").strip()
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        if not password:
            return False, "Password cannot be empty."
        try:
            user = user_service.get_user_by_id(sid)
        except DatabaseError as exc:
            return False, str(exc)
        if user is None or user["Password"] != encryptor.md5_hash(password):
            log_operation("login failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        is_admin = int(user["IsAdmin"] or 0)
        self.current_user = {
            "StudentId": user["StudentId"],
            "Name": user["Name"],
            "IsAdmin": is_admin,
            "tel": user["tel"],
        }
        role = "administrator" if is_admin == 1 else "regular user"
        log_operation("login", sid, f"login successful as {role}")
        return True, f"Welcome back, {user['Name']}! Logged in as {role}."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "logout")
        self.current_user = None


auth_service = AuthService()
