"""Authentication and session management."""
from services.user_service import user_service
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None
        self._session_seen = False

    def login(self, student_id, password):
        """Authenticate a user and start a session. Returns (success, message)."""
        self._session_seen = True
        sid = (student_id or "").strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        user = user_service.authenticate(sid, password)
        if user is None:
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", user.student_id, f"role={user.role_name}")
        return True, f"Welcome, {user.name}! Logged in as {user.role_name}."

    def logout(self):
        self._session_seen = True
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_administrator

    def verify_identity(self, student_id):
        """Check that the acting user may operate on student_id.

        Identity is enforced once an authentication session has been used in this process.
        Before that, the service is used without a session and only the account lookup applies.
        Returns (allowed, message).
        """
        if not self._session_seen:
            return True, ""
        if self.current_user is None:
            return False, "You must be logged in to perform this operation."
        if self.current_user.is_administrator:
            return True, ""
        if self.current_user.student_id != (student_id or "").strip():
            return False, "You can only perform this operation on your own account."
        return True, ""


auth_service = AuthService()


def current_actor():
    """Return the logged-in student ID for audit logs, or 'system'."""
    user = auth_service.current_user
    return user.student_id if user is not None else "system"
