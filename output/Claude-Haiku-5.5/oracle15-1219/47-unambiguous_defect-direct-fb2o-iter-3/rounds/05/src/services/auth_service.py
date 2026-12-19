"""Login, logout and session authentication."""
from services.session import session
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    @property
    def current_user(self):
        return session.current_user

    @current_user.setter
    def current_user(self, value):
        session.current_user = value

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        sid = "" if student_id is None else str(student_id).strip()
        ok, _ = validator.validate_student_id(sid)
        if not ok:
            log_operation("login_failed", sid or "unknown", "invalid student ID format")
            return False, "Invalid student ID or password."
        credentials = user_service.get_user_credentials(sid)
        if credentials is None or credentials["Password"] != encryptor.md5_hash(password):
            log_operation("login_failed", sid, "wrong credentials")
            return False, "Invalid student ID or password."
        self.current_user = {
            "StudentId": credentials["StudentId"],
            "Name": credentials["Name"],
            "IsAdmin": credentials["IsAdmin"],
            "tel": credentials["tel"],
        }
        log_operation("login", sid, "login success")
        role = "administrator" if self.is_admin() else "regular user"
        return True, f"Welcome, {credentials['Name']} ({role})!"

    def logout(self):
        if self.current_user:
            log_operation("logout", self.current_user["StudentId"], "logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return bool(self.current_user and self.current_user.get("IsAdmin"))


auth_service = AuthService()
