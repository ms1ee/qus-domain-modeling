"""Authentication service: login, logout and the currently logged-in user."""
from utils.database import db_manager, friendly_db_error
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Keeps track of the logged-in user and verifies credentials."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (bool success, str message)."""
        sid = "" if student_id is None else str(student_id).strip()
        if not sid:
            return False, "Student ID cannot be empty."
        raw = "" if password is None else str(password)
        if raw.strip() == "":
            return False, "Password cannot be empty."
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?",
                (sid,),
            )
        except Exception as exc:
            return False, friendly_db_error("login", exc)
        if not rows or rows[0]["Password"] != encryptor.md5_hash(raw):
            log_operation("LOGIN_FAILED", sid, "invalid student ID or password")
            return False, "Invalid student ID or password."
        record = rows[0]
        self.current_user = {
            "StudentId": record["StudentId"],
            "Name": record["Name"],
            "IsAdmin": int(record["IsAdmin"] or 0),
            "tel": record["tel"],
        }
        log_operation("LOGIN", sid, "login successful")
        return True, f"Welcome, {record['Name']}!"

    def logout(self):
        """Clear the logged-in user."""
        if self.current_user:
            log_operation("LOGOUT", self.current_user["StudentId"], "logout")
        self.current_user = None
        return True

    def is_admin(self):
        """Return True when the logged-in user is an administrator."""
        return bool(self.current_user) and self.current_user["IsAdmin"] == 1


auth_service = AuthService()
