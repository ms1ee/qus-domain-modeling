"""Authentication: login verification and the current session state."""
from services.user_service import user_service
from utils.database import DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        ok, message = validator.validate_student_id(student_id)
        if not ok:
            return False, message
        ok, message = validator.validate_password(password)
        if not ok:
            return False, message
        student_id = student_id.strip()
        try:
            user = user_service.get_user_by_id(student_id)
        except DatabaseError as exc:
            return False, str(exc)
        if user is None or user["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", student_id, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = {key: value for key, value in user.items() if key != "Password"}
        log_operation("LOGIN", student_id, "login successful")
        return True, f"Login successful. Welcome, {user['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user else "anonymous"


auth_service = AuthService()
