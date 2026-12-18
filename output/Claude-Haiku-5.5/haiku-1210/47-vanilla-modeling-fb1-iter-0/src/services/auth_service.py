"""Authentication service: login, logout and password change."""
import hmac
from typing import Optional

from models.user import User
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self) -> None:
        self.current_user: Optional[User] = None

    def login(self, student_id, password):
        ok, _ = validator.validate_student_id(student_id)
        if not ok or not password:
            return False, "Invalid student ID or password."
        user = user_service.get_user_by_id(str(student_id).strip())
        if user is None or not hmac.compare_digest(user.password, encryptor.md5_hash(password)):
            log_operation("LOGIN_FAILED", str(student_id).strip(), "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", user.student_id, "login successful")
        role = "administrator" if user.admin else "regular user"
        return True, f"Welcome, {user.name}! You are logged in as a {role}."

    def logout(self) -> None:
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "logout")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.admin

    def change_password(self, old_password, new_password):
        if self.current_user is None:
            return False, "Please log in first."
        if not hmac.compare_digest(self.current_user.password, encryptor.md5_hash(old_password or "")):
            return False, "The current password is incorrect."
        ok, err = validator.validate_password(new_password)
        if not ok:
            return False, err
        ok, msg = user_service.update_user(self.current_user.student_id, password=new_password)
        if ok:
            refreshed = user_service.get_user_by_id(self.current_user.student_id)
            if refreshed is not None:
                self.current_user = refreshed
            return True, "Password changed successfully."
        return ok, msg


auth_service = AuthService()
