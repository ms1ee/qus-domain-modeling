"""Authentication and session state."""
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        pwd = "" if password is None else str(password)
        if not sid or not pwd:
            return False, "Student ID and password are required."
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        if not rows or rows[0]["Password"] != encryptor.md5_hash(pwd):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        user = dict(rows[0])
        user.pop("Password", None)
        self.current_user = user
        log_operation("LOGIN", sid, "success")
        role = "administrator" if int(user.get("IsAdmin") or 0) == 1 else "regular user"
        return True, f"Login successful. Welcome, {user['Name']} ({role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.operator_id(), "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def operator_id(self):
        return self.current_user["StudentId"] if self.current_user else None


auth_service = AuthService()
