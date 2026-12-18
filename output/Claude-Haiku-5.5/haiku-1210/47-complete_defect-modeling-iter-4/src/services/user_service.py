"""User account management service."""
import sqlite3

from models.user import User
from services.inventory import refresh_inventory, renumber_queue
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

USER_COLUMNS = "StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime"


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    """CRUD operations and privilege management for user accounts."""

    def register_user(self, student_id, name, password, tel=None):
        sid = _clean(student_id)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_name(name)
        if not ok:
            return False, err
        ok, err = validator.validate_password(password)
        if not ok:
            return False, err
        tel_value = _clean(tel) or None
        if tel_value is not None:
            ok, err = validator.validate_tel(tel_value)
            if not ok:
                return False, err
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID {sid} already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, _clean(name), encryptor.md5_hash(password), tel_value),
            )
        except sqlite3.Error:
            return False, "Registration failed due to a database error."
        log_operation("register_user", sid, f"name={_clean(name)}")
        return True, f"Registration successful. Welcome, {_clean(name)} (Student ID: {sid})."

    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")
        return rows[0]["c"] if rows else 0

    def _count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return rows[0]["c"] if rows else 0

    def update_user(self, student_id, name=None, password=None, tel=None, operator_id=None):
        """Update the given fields; None or empty values leave a field unchanged."""
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if _clean(name):
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            assignments.append("Name = ?")
            params.append(_clean(name))
        if password:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if _clean(tel):
            ok, err = validator.validate_tel(tel)
            if not ok:
                return False, err
            assignments.append("tel = ?")
            params.append(_clean(tel))
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params))
        except sqlite3.Error:
            return False, "Update failed due to a database error."
        log_operation("update_user", operator_id or sid, f"target={sid}")
        return True, f"User {sid} updated successfully."

    def delete_user(self, student_id, operator_id=None):
        """Delete a user. Users with unreturned books, self-deletion and last-admin deletion are refused."""
        sid = _clean(student_id)
        if not sid:
            return False, "Student ID cannot be empty."
        if operator_id is not None and operator_id == sid:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    return False, "User not found."
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,)).fetchone()["c"]
                if active:
                    return False, f"User has {active} unreturned book(s). Return them before deletion."
                if row["IsAdmin"] == 1 and self._count_admins() <= 1:
                    return False, "Cannot delete the last administrator."
                affected = [r["BookId"] for r in conn.execute(
                    "SELECT DISTINCT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0",
                    (sid,)).fetchall()]
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
                for book_id in affected:
                    renumber_queue(conn, book_id)
                    refresh_inventory(book_id, conn)
        except sqlite3.Error as exc:
            log_error("delete_user", str(exc))
            return False, "Deletion failed due to a database error."
        log_operation("delete_user", operator_id or sid, f"target={sid}")
        return True, f"User {sid} and related records were deleted."

    def set_user_role(self, student_id, is_admin, operator_id=None):
        """Grant (True) or revoke (False) administrator privileges."""
        sid = _clean(student_id)
        target = self.get_user_by_id(sid)
        if target is None:
            return False, "User not found."
        if not is_admin and operator_id == sid:
            return False, "You cannot remove your own administrator privilege."
        if not is_admin and target.is_administrator and self._count_admins() <= 1:
            return False, "At least one administrator must remain in the system."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid))
        except sqlite3.Error:
            return False, "Role update failed due to a database error."
        role = "an administrator" if is_admin else "a regular user"
        log_operation("set_user_role", operator_id or sid, f"target={sid} role={role}")
        return True, f"User {sid} is now {role}."


user_service = UserService()
