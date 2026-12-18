"""Authentication and session state."""
import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text, validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = clean_text(student_id) or ""
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        if not password:
            return False, "Password cannot be empty."
        user = user_service.get_user_by_id(sid)
        if user is None or not hmac.compare_digest(user.password, encryptor.md5_hash(password)):
            log_operation("LOGIN_FAILED", sid, "Invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", sid, f"Logged in as {user.role_name()}")
        return True, f"Welcome, {user.name}! Role: {user.role_name()}."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "Logged out")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_administrator()

    def current_operator(self) -> str:
        return self.current_user.student_id if self.current_user is not None else "anonymous"

    def change_password(self, old_password, new_password):
        if self.current_user is None:
            return False, "You must be logged in to change your password."
        user = user_service.get_user_by_id(self.current_user.student_id)
        if user is None or not hmac.compare_digest(user.password, encryptor.md5_hash(old_password or "")):
            return False, "The current password is incorrect."
        ok, message = user_service.update_user(user.student_id, password=new_password)
        if ok:
            self.current_user = user_service.get_user_by_id(user.student_id)
        return ok, message


auth_service = AuthService()
