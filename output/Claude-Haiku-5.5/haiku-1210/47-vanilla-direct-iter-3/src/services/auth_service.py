"""Authentication and session management."""
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (bool success, str message)."""
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        if not password:
            return False, "Password cannot be empty."
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError:
            return False, "Login is unavailable because of a database error."
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", student_id, "invalid credentials")
            return False, "Invalid student ID or password."
        user = dict(rows[0])
        user.pop("Password", None)
        self.current_user = user
        log_operation("LOGIN", student_id, "login successful")
        role = "administrator" if self.is_admin() else "regular user"
        return True, f"Welcome, {user['Name']}! Logged in as {role}."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def refresh_current_user(self):
        """Reload the logged-in user's record (e.g. after a permission change)."""
        if self.current_user is None:
            return
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?",
                                            (self.current_user["StudentId"],))
        except DatabaseError:
            return
        if rows:
            user = dict(rows[0])
            user.pop("Password", None)
            self.current_user = user

    def change_password(self, old_password, new_password):
        if self.current_user is None:
            return False, "Please log in first."
        ok, error = validator.validate_password(new_password)
        if not ok:
            return False, error
        student_id = self.current_user["StudentId"]
        try:
            rows = db_manager.execute_query("SELECT Password FROM user WHERE StudentId = ?", (student_id,))
            if not rows or rows[0]["Password"] != encryptor.md5_hash(old_password):
                return False, "Current password is incorrect."
            db_manager.execute_update("UPDATE user SET Password = ? WHERE StudentId = ?",
                                      (encryptor.md5_hash(new_password), student_id))
        except DatabaseError:
            return False, "Password change failed because of a database error."
        log_operation("PASSWORD_CHANGE", student_id, "password changed")
        return True, "Password changed successfully."


auth_service = AuthService()
