"""Authentication and session management."""
import hmac

from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = str(student_id or "").strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime "
                "FROM user WHERE StudentId = ?",
                (sid,),
            )
        except DatabaseError:
            return False, "Login is unavailable because of a database error."
        if not rows or not hmac.compare_digest(rows[0]["Password"], encryptor.md5_hash(password)):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        user = rows[0]
        user.pop("Password", None)
        self.current_user = user
        role = "administrator" if int(user.get("IsAdmin") or 0) == 1 else "regular user"
        log_operation("user_login", sid, f"logged in as {role}")
        return True, f"Login successful. Welcome, {user['Name']}!"

    def logout(self):
        if self.current_user:
            log_operation("user_logout", self.current_user["StudentId"], "logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return bool(self.current_user) and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user else None


auth_service = AuthService()
