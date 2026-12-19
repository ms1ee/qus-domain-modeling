"""User account management: registration, CRUD and role assignment."""
import sqlite3

from services.auth_service import auth_service
from services.errors import BusinessRuleError
from utils.database import db_manager, query_in, update_in
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


class UserService:
    """CRUD operations on the user table. Passwords are stored as MD5 hashes."""

    def get_user_by_id(self, student_id):
        if student_id is None:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?",
                                        (str(student_id).strip(),))
        return rows[0] if rows else None

    def get_all_users(self):
        """All users without password hashes."""
        return db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
        )

    @staticmethod
    def _validate_profile(student_id, name, password, tel):
        checks = (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        )
        for valid, message in checks:
            if not valid:
                return False, message
        return True, ""

    @staticmethod
    def _count_admins(conn):
        return query_in(conn, "SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")[0]["total"]

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        valid, error = self._validate_profile(student_id, name, password, tel)
        if not valid:
            return False, error
        sid = str(student_id).strip()
        clean_name = str(name).strip()
        clean_tel = str(tel).strip() if tel and str(tel).strip() else None
        try:
            with db_manager.transaction() as conn:
                if query_in(conn, "SELECT 1 FROM user WHERE StudentId = ?", (sid,)):
                    raise BusinessRuleError(f"Student ID '{sid}' is already registered.")
                update_in(conn,
                          "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                          (sid, clean_name, encryptor.md5_hash(password), clean_tel))
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("register_user", str(exc))
            return False, "Registration failed because of a database error. Please try again later."
        log_operation("register_user", sid, "new account registered")
        return True, f"Registration successful! Welcome, {clean_name} (Student ID: {sid})."

    def create_user(self, student_id, name, password, tel=None, is_admin=False):
        """Administrator-created account, optionally with administrator privileges."""
        ok, message = self.register_user(student_id, name, password, tel)
        if not ok or not is_admin:
            return ok, message
        ok, role_message = self.set_user_role(student_id, True)
        if not ok:
            return False, role_message
        return True, message + " Administrator privileges granted."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None means 'leave unchanged'."""
        sid = str(student_id).strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            valid, error = validator.validate_name(name)
            if not valid:
                return False, error
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if password is not None:
            valid, error = validator.validate_password(password)
            if not valid:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            valid, error = validator.validate_tel(tel)
            if not valid:
                return False, error
            assignments.append("tel = ?")
            params.append(str(tel).strip() or None)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            rows = db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", params)
        except sqlite3.Error as exc:
            log_error("update_user", str(exc))
            return False, "Update failed due to a database error."
        if rows == 0:
            return False, "Update failed."
        log_operation("update_user", auth_service.current_actor_id(), f"updated account {sid}")
        return True, f"User '{sid}' updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges."""
        sid = str(student_id).strip()
        target = self.get_user_by_id(sid)
        if target is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                if not is_admin and target["IsAdmin"] == 1 and self._count_admins(conn) <= 1:
                    raise BusinessRuleError("At least one administrator must remain in the system.")
                update_in(conn,
                          "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                          (1 if is_admin else 0, sid))
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("set_user_role", str(exc))
            return False, "Role change failed due to a database error."
        role = "administrator" if is_admin else "regular user"
        log_operation("change_role", auth_service.current_actor_id(), f"{sid} is now {role}")
        return True, f"User '{sid}' is now a {role}."

    def delete_user(self, student_id):
        """Delete a user. Users with circulation records or the last administrator cannot be deleted."""
        sid = str(student_id).strip()
        try:
            with db_manager.transaction() as conn:
                rows = query_in(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    raise BusinessRuleError("User not found.")
                if rows[0]["IsAdmin"] == 1 and self._count_admins(conn) <= 1:
                    raise BusinessRuleError("The last administrator account cannot be deleted.")
                history = query_in(conn, "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ?",
                                   (sid,))[0]["total"]
                if history:
                    raise BusinessRuleError("This user has circulation records and cannot be deleted.")
                update_in(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("delete_user", str(exc))
            return False, "Deletion failed due to a database error."
        log_operation("delete_user", auth_service.current_actor_id(), f"deleted account {sid}")
        return True, f"User '{sid}' deleted."


user_service = UserService()
