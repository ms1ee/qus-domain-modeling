"""User account management: registration, authentication, and CRUD operations."""
import sqlite3

from config import settings
from services.operator import current_operator
from utils.database import DB_ERRORS, DB_ERROR_MESSAGE, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator

USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _clean(value):
    return value.strip() if isinstance(value, str) else value


class UserService:
    """User account operations. Administrator checks are performed by the menus."""

    def get_user_by_id(self, student_id):
        if not isinstance(student_id, str) or student_id == "":
            return None
        rows = db_manager.execute_query(
            f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (student_id,))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")

    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM user")
        return rows[0]["total"] if rows else 0

    def authenticate(self, student_id, password):
        """Return the user (without password) when credentials match, otherwise None."""
        if not isinstance(student_id, str) or not isinstance(password, str):
            return None
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime "
            "FROM user WHERE StudentId = ?", (student_id,))
        if not rows:
            return None
        row = rows[0]
        if row["Password"] != encryptor.md5_hash(password):
            return None
        row.pop("Password", None)
        return row

    def create_user(self, student_id, name, password, tel=None, is_admin=0):
        student_id = _clean(student_id)
        name = _clean(name)
        tel = _clean(tel) or None
        checks = [
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
        ]
        if tel is not None:
            checks.append(validator.validate_tel(tel))
        for ok, message in checks:
            if not ok:
                return False, message
        if self.get_user_by_id(student_id) is not None:
            return False, "This student ID is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (student_id, name, encryptor.md5_hash(password), 1 if is_admin else 0, tel),
            )
        except sqlite3.IntegrityError:
            return False, "This student ID is already registered."
        except DB_ERRORS as exc:
            log_error("user registration", str(exc))
            return False, DB_ERROR_MESSAGE
        role = "administrator" if is_admin else "regular user"
        log_operation("user registration", current_operator(), f"student_id={student_id}; role={role}")
        return True, f"Registration successful. Welcome, {name}! Your student ID is {student_id}."

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        return self.create_user(student_id, name, password, tel, is_admin=0)

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update any provided fields (None means unchanged). Returns (success, message)."""
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, message = validator.validate_name(_clean(name))
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(_clean(name))
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            tel = _clean(tel)
            if tel == "":
                assignments.append("tel = ?")
                params.append(None)
            else:
                ok, message = validator.validate_tel(tel)
                if not ok:
                    return False, message
                assignments.append("tel = ?")
                params.append(tel)
        if not assignments:
            return False, "No changes were provided."
        params.append(student_id)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params))
        except DB_ERRORS as exc:
            log_error("user update", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("user update", current_operator(), f"student_id={student_id}; fields={len(assignments)}")
        return True, "User information updated successfully."

    def _admin_count(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")
        return rows[0]["total"] if rows else 0

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges. Returns (success, message)."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        operator = current_operator()
        if not is_admin:
            if operator == student_id:
                return False, "You cannot remove your own administrator privileges."
            if user["IsAdmin"] and self._admin_count() <= 1:
                return False, "At least one administrator must remain in the system."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ? WHERE StudentId = ?",
                (1 if is_admin else 0, student_id))
        except DB_ERRORS as exc:
            log_error("role change", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("role change", operator, f"student_id={student_id}; admin={bool(is_admin)}")
        role = "Administrator" if is_admin else "Regular user"
        return True, f"Role of {student_id} updated to {role}."

    def delete_user(self, student_id):
        """Delete a user account. Accounts with circulation records cannot be deleted."""
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        operator = current_operator()
        if operator == student_id:
            return False, "You cannot delete the account you are logged in with."
        rows = db_manager.execute_query(
            "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ?", (student_id,))
        if rows and rows[0]["total"] > 0:
            return False, "This user has circulation records and cannot be deleted."
        try:
            db_manager.execute_update("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except DB_ERRORS as exc:
            log_error("user delete", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("user delete", operator, f"student_id={student_id}")
        return True, f"User {student_id} deleted."

    def ensure_default_admin(self):
        """Create the default administrator if no administrator exists."""
        if self._admin_count() > 0:
            return True
        if self.get_user_by_id(settings.DEFAULT_ADMIN_ID) is not None:
            try:
                db_manager.execute_update(
                    "UPDATE user SET IsAdmin = 1 WHERE StudentId = ?", (settings.DEFAULT_ADMIN_ID,))
            except DB_ERRORS as exc:
                log_error("default admin", str(exc))
                return False
            log_system_event("default admin", "existing account promoted to administrator")
            return True
        ok, _ = self.create_user(
            settings.DEFAULT_ADMIN_ID,
            settings.DEFAULT_ADMIN_NAME,
            settings.DEFAULT_ADMIN_PASSWORD,
            "0000000000",
            is_admin=1,
        )
        if ok:
            print(f"Default administrator created: ID '{settings.DEFAULT_ADMIN_ID}', "
                  f"password '{settings.DEFAULT_ADMIN_PASSWORD}'. Please change it after first login.")
            log_system_event("default admin", "default administrator created")
        return ok


user_service = UserService()
