"""User account management service. Role checks are performed by the menus."""
import sqlite3

from services.common import ACTIVE_LOAN_SQL, ACTIVE_RESERVATION_SQL, clean_text, current_actor
from utils.database import TransactionAbort, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"
DB_ERROR_MESSAGE = "A database error occurred. Please try again."


class UserService:
    """CRUD operations and role management for user accounts."""

    def get_user_by_id(self, student_id):
        sid = clean_text(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")

    def get_admin_count(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return int(rows[0]["c"]) if rows else 0

    def register_user(self, student_id, name, password, tel=None):
        """Create a regular user. Returns (bool success, str message)."""
        sid = clean_text(student_id)
        uname = clean_text(name)
        contact = clean_text(tel)
        for ok, msg in (
            validator.validate_student_id(sid),
            validator.validate_name(uname),
            validator.validate_password(password),
            validator.validate_contact(contact),
        ):
            if not ok:
                return False, msg
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' already exists."
        ok = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (sid, uname, encryptor.md5_hash(password), contact or None),
        )
        if not ok:
            return False, "Registration failed. The student ID may already exist."
        log_operation("register user", current_actor(), f"student_id={sid} name={uname}")
        return True, f"Registration successful! Welcome, {uname} (Student ID: {sid})."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update profile fields. None/blank means unchanged; tel '' clears the contact."""
        sid = clean_text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            uname = clean_text(name)
            ok, msg = validator.validate_name(uname)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(uname)
        if password:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            contact = clean_text(tel)
            if contact:
                ok, msg = validator.validate_contact(contact)
                if not ok:
                    return False, msg
            assignments.append("tel = ?")
            params.append(contact or None)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        ok = db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
        )
        if not ok:
            return False, DB_ERROR_MESSAGE
        log_operation("update user", current_actor(), f"student_id={sid} fields={len(assignments) - 1}")
        return True, f"User '{sid}' updated successfully."

    def set_admin_role(self, student_id, is_admin):
        """Grant or revoke the administrator role."""
        sid = clean_text(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if target == 0 and int(user["IsAdmin"]) == 1 and self.get_admin_count() <= 1:
            return False, "Cannot remove the role of the last administrator."
        if int(user["IsAdmin"]) == target:
            return True, f"User '{sid}' already has this role."
        ok = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?", (target, sid)
        )
        if not ok:
            return False, DB_ERROR_MESSAGE
        role = "administrator" if target == 1 else "regular user"
        log_operation("change role", current_actor(), f"student_id={sid} role={role}")
        return True, f"User '{sid}' is now a {role}."

    def delete_user(self, student_id):
        """Delete a user and their history. Refused while loans or reservations are active."""
        sid = clean_text(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                busy = conn.execute(
                    f"SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                    f"AND (({ACTIVE_LOAN_SQL}) OR ({ACTIVE_RESERVATION_SQL}))",
                    (sid,),
                ).fetchone()["c"]
                if busy:
                    raise TransactionAbort("This user still has active loans or reservations. Return them first.")
                if int(user["IsAdmin"]) == 1:
                    admins = conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
                    if admins <= 1:
                        raise TransactionAbort("Cannot delete the last administrator.")
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except TransactionAbort as exc:
            return False, str(exc)
        except sqlite3.Error:
            return False, DB_ERROR_MESSAGE
        log_operation("delete user", current_actor(), f"student_id={sid}")
        return True, f"User '{sid}' has been deleted."


user_service = UserService()
