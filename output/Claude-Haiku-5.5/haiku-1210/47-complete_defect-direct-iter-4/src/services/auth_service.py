"""Authentication and session management."""
from utils.database import db_manager, DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Holds the logged-in session."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_password(password)
        if not ok:
            return False, msg
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?",
                (sid,))
        except DatabaseError as exc:
            return False, str(exc)
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        row = rows[0]
        self.current_user = {
            "StudentId": row["StudentId"],
            "Name": row["Name"],
            "IsAdmin": int(row["IsAdmin"] or 0),
            "tel": row["tel"],
        }
        log_operation("LOGIN", sid, "login successful")
        role = "administrator" if self.is_admin() else "regular user"
        return True, f"Login successful. Welcome, {row['Name']} ({role})."

    def logout(self):
        if self.current_user:
            log_operation("LOGOUT", self.current_user["StudentId"], "logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return bool(self.current_user) and int(self.current_user.get("IsAdmin", 0)) == 1


auth_service = AuthService()
