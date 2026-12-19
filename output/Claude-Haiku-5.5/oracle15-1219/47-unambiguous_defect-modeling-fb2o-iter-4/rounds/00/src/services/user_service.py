"""User account management: registration, lookup, update, permissions and deletion."""
import sqlite3

from services.book_service import remove_from_queue
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERRORS = (sqlite3.Error, OSError)


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class UserService:
    """CRUD and permission operations on user accounts."""

    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if sid is None:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
        )

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        sid = _clean(student_id) or ""
        display_name = _clean(name) or ""
        contact = _clean(tel)
        for valid, error in (
            validator.validate_student_id(sid),
            validator.validate_name(display_name),
            validator.validate_password(password),
            validator.validate_tel(contact or ""),
        ):
            if not valid:
                return False, error
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."
        ok = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (sid, display_name, encryptor.md5_hash(password), contact),
        )
        if not ok:
            return False, "Registration failed because of a database error."
        log_operation("register_user", sid, f"name={display_name}")
        return True, f"Registration successful! Welcome, {display_name}. Your student ID is {sid}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. Empty values keep the current data."""
        sid = _clean(student_id)
        if sid is None or self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if _clean(name):
            valid, error = validator.validate_name(name)
            if not valid:
                return False, error
            assignments.append("Name = ?")
            params.append(_clean(name))
        if password:
            valid, error = validator.validate_password(password)
            if not valid:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if _clean(tel):
            valid, error = validator.validate_tel(tel)
            if not valid:
                return False, error
            assignments.append("tel = ?")
            params.append(_clean(tel))
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        sql = f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?"
        if not db_manager.execute_update(sql, tuple(params)):
            return False, "Update failed because of a database error."
        log_operation("update_user", sid, f"fields={len(assignments) - 1}")
        return True, f"User {sid} updated successfully."

    def set_admin(self, student_id, is_admin):
        """Set the privilege level (True = administrator, False = regular user)."""
        sid = _clean(student_id)
        if sid is None or self.get_user_by_id(sid) is None:
            return False, "User not found."
        flag = 1 if is_admin else 0
        if not db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?", (flag, sid)
        ):
            return False, "Permission change failed because of a database error."
        role = "an administrator" if flag else "a regular user"
        log_operation("set_privilege", sid, f"is_admin={flag}")
        return True, f"User {sid} is now {role}."

    def delete_user(self, student_id):
        """Delete a user. Refused while the user still has unreturned books."""
        sid = _clean(student_id)
        if sid is None or self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as tx:
                active = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )[0]["c"]
                if active:
                    result = (False, f"User {sid} still has {active} unreturned book(s) and cannot be deleted.")
                else:
                    for reservation in tx.query(
                        "SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0", (sid,)
                    ):
                        remove_from_queue(tx, sid, reservation["BookId"])
                    tx.update("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                    tx.update("DELETE FROM user WHERE StudentId = ?", (sid,))
                    result = (True, f"User {sid} and related circulation records were deleted.")
            if result[0]:
                log_operation("delete_user", sid, "account deleted")
            return result
        except DB_ERRORS as exc:
            log_error("delete_user", str(exc))
            return False, "Deletion failed because of a database error."

    def verify_login(self, student_id, password):
        """Return the user row when the MD5 hash of password matches, otherwise None."""
        user = self.get_user_by_id(student_id)
        if user is None or password is None:
            return None
        if user["Password"] == encryptor.md5_hash(password):
            return user
        return None


user_service = UserService()
