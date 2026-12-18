"""Login session management."""

from utils.database import DB_ERRORS, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text, validator


class AuthService:
    """Authenticates users and keeps track of the logged-in account."""

    def __init__(self) -> None:
        self.current_user = None

    def login(self, student_id, password) -> tuple:
        """Check credentials. Returns (success, message)."""
        sid = clean_text(student_id) or ""
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        if not password:
            return False, "Password cannot be empty."
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?",
                (sid,),
            )
        except DB_ERRORS:
            return False, "Unable to access the database right now. Please try again later."
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("login_failed", sid, "invalid student ID or password")
            return False, "Invalid student ID or password."
        row = rows[0]
        is_admin = int(row["IsAdmin"] or 0)
        self.current_user = {
            "StudentId": row["StudentId"],
            "Name": row["Name"],
            "IsAdmin": is_admin,
            "tel": row["tel"],
        }
        log_operation("login", sid, f"role={'administrator' if is_admin else 'regular user'}")
        return True, f"Login successful. Welcome, {row['Name']}!"

    def logout(self) -> None:
        """Clear the current session."""
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "session ended")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and bool(self.current_user.get("IsAdmin"))

    def actor_id(self) -> str:
        """Identifier of the logged-in user for audit logs."""
        return self.current_user["StudentId"] if self.current_user else "system"


auth_service = AuthService()
