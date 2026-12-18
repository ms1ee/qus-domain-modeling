"""Authentication service: login, logout and current session."""
import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        user = user_service.get_user_by_id(sid) if sid else None
        supplied_hash = encryptor.md5_hash(password or "")
        if user is None or not hmac.compare_digest(user["Password"], supplied_hash):
            log_operation("login_failed", sid or "unknown", "Invalid credentials")
            return False, "Invalid student ID or password."

        self.current_user = {key: value for key, value in user.items() if key != "Password"}
        log_operation("login", sid, "User logged in")
        role = "administrator" if self.is_admin() else "regular user"
        return True, f"Login successful. Welcome, {user['Name']} ({role})!"

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "User logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def actor_id(self):
        return self.current_user["StudentId"] if self.current_user else "anonymous"


auth_service = AuthService()
