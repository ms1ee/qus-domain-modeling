"""User account service: registration, lookup, maintenance and permission settings."""
import sqlite3

from services.auth_service import auth_service
from utils.database import db_manager, fetch_count, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR = "A database error occurred. Please try again later."
USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _text(value):
    return "" if value is None else str(value).strip()


class UserService:
    """CRUD operations and permission management for user accounts."""

    def register_user(self, student_id, name, password, tel=None):
        student_id = _text(student_id)
        name = _text(name)
        tel = _text(tel)
        for ok, msg in (validator.validate_student_id(student_id),
                        validator.validate_name(name),
                        validator.validate_password(password)):
            if not ok:
                return False, msg
        if tel:
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
        try:
            with db_manager.transaction() as conn:
                exists = fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,))
                if exists is not None:
                    return False, f"Student ID '{student_id}' is already registered."
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (student_id, name, encryptor.md5_hash(password), tel or None),
                )
        except sqlite3.Error as exc:
            log_error("register_user", str(exc))
            return False, DB_ERROR
        log_operation("register_user", auth_service.actor_id(), f"new_user={student_id}")
        return True, f"Registration successful! Welcome, {name} (student ID: {student_id})."

    def get_user_by_id(self, student_id):
        """Return the user record (without password hash) or None."""
        student_id = _text(student_id)
        if not student_id:
            return None
        rows = db_manager.execute_query(
            f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (student_id,))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")

    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")
        return int(rows[0]["c"]) if rows else 0

    def count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return int(rows[0]["c"]) if rows else 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. Empty values leave the field unchanged."""
        student_id = _text(student_id)
        if self.get_user_by_id(student_id) is None:
            return False, f"User '{student_id}' does not exist."
        assignments, params, changed = [], [], []
        if name:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(_text(name))
            changed.append("name")
        if password:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if tel:
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(_text(tel))
            changed.append("tel")
        if not assignments:
            return False, "No changes were provided."
        params.append(student_id)
        try:
            with db_manager.transaction() as conn:
                conn.execute(
                    f"UPDATE user SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ?", params)
        except sqlite3.Error as exc:
            log_error("update_user", str(exc))
            return False, DB_ERROR
        if auth_service.current_user and auth_service.current_user["StudentId"] == student_id:
            auth_service.refresh_current_user()
        log_operation("update_user", auth_service.actor_id(),
                      f"user={student_id} fields={','.join(changed)}")
        return True, f"User '{student_id}' updated successfully."

    def set_admin_flag(self, student_id, is_admin):
        """Grant or revoke administrator rights."""
        student_id = _text(student_id)
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, f"User '{student_id}' does not exist."
        target = 1 if is_admin else 0
        if int(user["IsAdmin"] or 0) == target:
            return True, f"User '{student_id}' already has this role."
        if target == 0 and self.count_admins() <= 1:
            return False, "Cannot remove administrator rights: at least one administrator must remain."
        try:
            with db_manager.transaction() as conn:
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (target, student_id))
        except sqlite3.Error as exc:
            log_error("set_admin_flag", str(exc))
            return False, DB_ERROR
        if auth_service.current_user and auth_service.current_user["StudentId"] == student_id:
            auth_service.refresh_current_user()
        log_operation("set_permission", auth_service.actor_id(),
                      f"user={student_id} is_admin={target}")
        role = "an administrator" if target else "a regular user"
        return True, f"User '{student_id}' is now {role}."

    def delete_user(self, student_id):
        """Delete a user. Users with active loans or reservations cannot be deleted."""
        student_id = _text(student_id)
        if self.get_user_by_id(student_id) is None:
            return False, f"User '{student_id}' does not exist."
        if auth_service.current_user and auth_service.current_user["StudentId"] == student_id:
            return False, "You cannot delete the account you are currently logged in with."
        try:
            with db_manager.transaction() as conn:
                active = fetch_count(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)", (student_id,))
                if active:
                    return False, "This user has active loans or reservations and cannot be deleted."
                row = fetch_one(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if row and int(row["IsAdmin"] or 0) == 1:
                    admins = fetch_count(conn, "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
                    if admins <= 1:
                        return False, "Cannot delete the last administrator account."
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except sqlite3.Error as exc:
            log_error("delete_user", str(exc))
            return False, DB_ERROR
        log_operation("delete_user", auth_service.actor_id(), f"deleted_user={student_id}")
        return True, f"User '{student_id}' has been deleted."


user_service = UserService()
