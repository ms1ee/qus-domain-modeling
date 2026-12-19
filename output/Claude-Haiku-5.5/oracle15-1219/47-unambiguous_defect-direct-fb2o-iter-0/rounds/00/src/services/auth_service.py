"""Authentication: login, logout, role checks and password change."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text, first_error, validator


class AuthService:
    """Tracks the logged-in user and checks their role."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user by student ID and password. Returns (success, message)."""
        sid = clean_text(student_id)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message
        if not password:
            return False, "Password cannot be empty."
        user = user_service.get_user_by_id(sid)
        if user is None or user["Password"] != encryptor.md5_hash(password):
            log_operation("login_failed", sid, "Invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = {key: value for key, value in user.items() if key != "Password"}
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("login", sid, f"Logged in as {role}")
        return True, f"Welcome, {user['Name']}! Logged in as {role}."

    def logout(self):
        """Clear the current session."""
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "Logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def change_password(self, old_password, new_password):
        """Change the logged-in user's password after verifying the old one. Returns (success, message)."""
        if self.current_user is None:
            return False, "You must be logged in to change your password."
        sid = self.current_user["StudentId"]
        user = user_service.get_user_by_id(sid)
        if user is None or user["Password"] != encryptor.md5_hash(old_password or ""):
            return False, "The current password is incorrect."
        error = first_error(validator.validate_password(new_password))
        if error:
            return False, error
        ok, message = user_service.update_user(sid, password=new_password)
        if ok:
            log_operation("change_password", sid, "Password changed")
            return True, "Password changed successfully."
        return False, message


auth_service = AuthService()
