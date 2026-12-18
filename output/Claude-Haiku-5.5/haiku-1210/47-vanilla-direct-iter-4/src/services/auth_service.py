"""Authentication: login, logout, role checks and password changes."""
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text, validator


class AuthService:
    """Keeps track of the logged-in user."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        sid = clean_text(student_id)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        if password is None or str(password) == "":
            return False, "Password cannot be empty."
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?",
                (sid,),
            )
        except DatabaseError:
            return False, "The database is unavailable. Please try again later."
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "Invalid credentials")
            return False, "Invalid student ID or password."
        user = dict(rows[0])
        user.pop("Password", None)
        self.current_user = user
        log_operation("LOGIN", sid, "User logged in")
        return True, f"Welcome, {user['Name']}!"

    def logout(self):
        """Log out the current user."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "User logged out")
        self.current_user = None
        return True

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_operator(self):
        """Return the student ID of the logged-in user for audit logs."""
        return self.current_user["StudentId"] if self.current_user else "anonymous"

    def change_password(self, old_password, new_password):
        """Change the logged-in user's password. Returns (success, message)."""
        if not self.is_logged_in():
            return False, "You must log in first."
        sid = self.current_user["StudentId"]
        try:
            rows = db_manager.execute_query("SELECT Password FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "The database is unavailable. Please try again later."
        if not rows or rows[0]["Password"] != encryptor.md5_hash(old_password or ""):
            return False, "The current password is incorrect."
        ok, msg = validator.validate_password(new_password)
        if not ok:
            return False, msg
        try:
            db_manager.execute_update(
                "UPDATE user SET Password = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (encryptor.md5_hash(new_password), sid),
            )
        except DatabaseError:
            return False, "Password change failed due to a database error."
        log_operation("PASSWORD_CHANGE", sid, "Password changed")
        return True, "Password changed successfully."


auth_service = AuthService()
