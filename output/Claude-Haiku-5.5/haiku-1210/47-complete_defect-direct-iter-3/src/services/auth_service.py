"""Authentication and session management."""
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Holds the logged-in session and verifies credentials."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message
        ok, message = validator.validate_password(password)
        if not ok:
            return False, message
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?", (sid,)
            )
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
        log_operation("LOGIN", sid, "success")
        return True, f"Welcome, {row['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def require_admin(self):
        """Return True only if an administrator is logged in (menus call this before admin actions)."""
        return self.is_admin()

    def actor_id(self):
        return self.current_user["StudentId"] if self.current_user else "system"


auth_service = AuthService()
