"""Login, logout and session state for the current user."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation, set_session_user


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        user = user_service.get_user_by_id(sid)
        if user is None or user["Password"] != encryptor.md5_hash(password):
            log_operation("user_login_failed", sid, "Invalid credentials supplied")
            return False, "Invalid student ID or password."
        self.current_user = user
        set_session_user(sid)
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("user_login", sid, f"Login successful as {role}")
        return True, f"Welcome, {user['Name']}! Logged in as {role}."

    def logout(self):
        if self.current_user is not None:
            log_operation("user_logout", self.current_user["StudentId"], "Logout")
        self.current_user = None
        set_session_user(None)

    def refresh_current_user(self):
        """Reload the logged-in user's record (e.g. after a role change)."""
        if self.current_user is None:
            return
        fresh = user_service.get_user_by_id(self.current_user["StudentId"])
        if fresh is None:
            self.logout()
        else:
            self.current_user = fresh

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1


auth_service = AuthService()
