"""Login session management and role checks."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        student_id = (student_id or "").strip()
        creds = user_service.get_user_credentials(student_id)
        if creds is None or creds["Password"] != encryptor.md5_hash(password or ""):
            log_operation("login_failed", student_id or "unknown", "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = {
            "StudentId": creds["StudentId"],
            "Name": creds["Name"],
            "IsAdmin": int(creds["IsAdmin"] or 0),
        }
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("login", creds["StudentId"], f"role={role}")
        return True, f"Login successful. Welcome, {creds['Name']} ({role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user["IsAdmin"] == 1

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user else None

    def operator_id(self):
        return self.current_student_id() or "system"

    def require_admin(self):
        """Return True for administrators; otherwise print a denial message and return False."""
        if self.is_admin():
            return True
        print("Access denied: administrator privileges are required.")
        return False


auth_service = AuthService()
