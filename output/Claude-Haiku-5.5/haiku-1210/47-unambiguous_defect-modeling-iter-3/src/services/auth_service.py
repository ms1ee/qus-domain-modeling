"""Login session management and identity helpers."""
import hmac

from models.entities import User
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self) -> None:
        self.current_user = None

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        if not password:
            return False, "Password cannot be empty."
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        if not rows or not hmac.compare_digest(str(rows[0]["Password"]),
                                               encryptor.md5_hash(password)):
            log_operation("login failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        user = User.from_row(rows[0])
        self.current_user = user
        log_operation("login", sid, f"role={user.role_name}")
        return True, f"Login successful. Welcome, {user.name}!"

    def logout(self) -> None:
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_administrator

    def actor_id(self) -> str:
        return self.current_user.student_id if self.current_user is not None else "anonymous"


auth_service = AuthService()
