"""Authentication and session management."""
import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (bool success, str message)."""
        sid = clean_text(student_id)
        if not sid or not password:
            return False, "Student ID and password are required."
        record = user_service.get_user_with_password(sid)
        if record is None or not hmac.compare_digest(
                str(record["Password"]), encryptor.md5_hash(password)):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = {
            "StudentId": record["StudentId"],
            "Name": record["Name"],
            "IsAdmin": int(record["IsAdmin"] or 0),
            "tel": record["tel"],
        }
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("login", sid, f"role={role}")
        return True, f"Welcome, {record['Name']}! You are logged in as {role}."

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin", 0)) == 1


auth_service = AuthService()


def current_actor():
    """Return the student ID of the logged-in user, or None."""
    user = auth_service.current_user
    return user["StudentId"] if user else None
