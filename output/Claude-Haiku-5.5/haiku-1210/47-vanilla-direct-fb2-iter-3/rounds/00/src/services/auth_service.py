"""Authentication: login, logout, password change and role checks."""

from utils.database import db_manager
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
        if not password:
            return False, "Password cannot be empty."
        sid = str(student_id).strip()
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?", (sid,)
        )
        if not rows:
            log_operation("login_failed", sid, "unknown student ID")
            return False, "Invalid student ID or password."
        row = rows[0]
        if row["Password"] != encryptor.md5_hash(password):
            log_operation("login_failed", sid, "wrong password")
            return False, "Invalid student ID or password."
        self.current_user = {key: value for key, value in row.items() if key != "Password"}
        log_operation("login", sid, "login successful")
        role = "administrator" if int(self.current_user["IsAdmin"] or 0) == 1 else "regular user"
        return True, f"Welcome, {self.current_user['Name']} (logged in as {role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def change_password(self, old_password, new_password):
        if self.current_user is None:
            return False, "Please log in first."
        sid = self.current_user["StudentId"]
        rows = db_manager.execute_query("SELECT Password FROM user WHERE StudentId = ?", (sid,))
        if not rows:
            return False, "User account not found."
        if rows[0]["Password"] != encryptor.md5_hash(old_password or ""):
            return False, "Current password is incorrect."
        ok, message = validator.validate_password(new_password)
        if not ok:
            return False, message
        if new_password == old_password:
            return False, "The new password must be different from the current password."
        saved = db_manager.execute_update(
            "UPDATE user SET Password = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (encryptor.md5_hash(new_password), sid),
        )
        if saved:
            log_operation("change_password", sid, "password changed")
            return True, "Password changed successfully."
        return False, "Password change failed due to a database error."


auth_service = AuthService()
