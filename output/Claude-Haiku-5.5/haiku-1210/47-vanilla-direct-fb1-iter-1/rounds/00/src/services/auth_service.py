"""Authentication: login, logout and the currently logged-in user."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Holds the logged-in user and verifies passwords."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        user = user_service.get_user_by_id(student_id)
        if user is None or user["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", student_id or "unknown", "Invalid student ID or password")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user["IsAdmin"] == 1 else "regular user"
        log_operation("LOGIN", user["StudentId"], f"Login successful ({role})")
        return True, f"Login successful. Welcome, {user['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "User logged out")
            self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user["IsAdmin"] == 1

    def actor_id(self):
        return self.current_user["StudentId"] if self.current_user is not None else "anonymous"

    def change_password(self, old_password, new_password):
        if not self.is_logged_in():
            return False, "Please log in first."
        student_id = self.current_user["StudentId"]
        user = user_service.get_user_by_id(student_id)
        if user is None or user["Password"] != encryptor.md5_hash(old_password):
            return False, "The current password is incorrect."
        valid, message = user_service.update_user(student_id, password=new_password)
        if valid:
            self.current_user = user_service.get_user_by_id(student_id)
            log_operation("PASSWORD_CHANGE", student_id, "Password changed")
        return valid, ("Password changed successfully." if valid else message)


auth_service = AuthService()
