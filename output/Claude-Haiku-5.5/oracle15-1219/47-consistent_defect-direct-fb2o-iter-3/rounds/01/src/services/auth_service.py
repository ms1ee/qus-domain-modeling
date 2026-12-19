"""Authentication: login, logout and the currently logged-in user."""
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None  # dict of the logged-in user (without password), or None

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        raw_password = "" if password is None else str(password)
        if not sid or not raw_password:
            return False, "Student ID and password are required."
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime "
                "FROM user WHERE StudentId = ?",
                (sid,),
            )
        except DatabaseError:
            return False, "The database is unavailable. Please try again later."
        if not rows or rows[0]["Password"] != encryptor.md5_hash(raw_password):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        user = {key: value for key, value in rows[0].items() if key != "Password"}
        self.current_user = user
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("login", sid, f"logged in as {role}")
        return True, f"Welcome, {user['Name']}! Role: {role}."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "logged out")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        if self.current_user is None:
            return False
        return int(self.current_user.get("IsAdmin") or 0) == 1

    def actor(self) -> str:
        """Identifier of the operator for logging purposes."""
        if self.current_user is None:
            return "anonymous"
        return str(self.current_user["StudentId"])


auth_service = AuthService()
