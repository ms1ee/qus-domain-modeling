"""User account management: registration, queries, updates, deletion and privileges."""
import sqlite3

from services.auth_service import auth_service
from services.borrow_service import remove_reservation_tx
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


class UserService:
    def _actor(self):
        return auth_service.actor_id()

    def get_user_by_id(self, student_id):
        sid = str(student_id or "").strip()
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")

    def register_user(self, student_id, name, password, tel=None):
        """Register a new regular user. Returns (success, message)."""
        for valid, msg in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ):
            if not valid:
                return False, msg
        sid = str(student_id).strip()
        display_name = str(name).strip()
        contact = str(tel).strip() if tel else ""
        contact = contact or None
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID {sid} is already registered."
        rowcount = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (sid, display_name, encryptor.md5_hash(password), contact),
        )
        if rowcount != 1:
            return False, "Registration failed due to a database error. Please try again."
        log_operation("register_user", self._actor(), f"new student={sid}")
        return True, f"Registration successful! Welcome, {display_name}. Your student ID is {sid}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None means 'leave unchanged'."""
        sid = str(student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments = []
        params = []
        if name is not None:
            valid, msg = validator.validate_name(name)
            if not valid:
                return False, msg
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if password is not None:
            valid, msg = validator.validate_password(password)
            if not valid:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            valid, msg = validator.validate_tel(tel)
            if not valid:
                return False, msg
            assignments.append("tel = ?")
            params.append(str(tel).strip() or None)
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        rowcount = db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
        )
        if rowcount != 1:
            return False, "Update failed due to a database error."
        log_operation("update_user", self._actor(), f"student={sid}")
        return True, "User information updated successfully."

    def delete_user(self, student_id):
        """Delete a user and their circulation records. Refused while books are on loan."""
        sid = str(student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        if auth_service.current_user and auth_service.current_user["StudentId"] == sid:
            return False, "You cannot delete the account you are currently logged in with."
        try:
            with db_manager.transaction() as conn:
                loans = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()["c"]
                if loans:
                    return False, f"User has {loans} unreturned book(s). They must return them before deletion."
                reserved = conn.execute(
                    "SELECT DISTINCT BookId FROM user_book WHERE StudentId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid,),
                ).fetchall()
                for row in reserved:
                    remove_reservation_tx(conn, sid, row["BookId"])
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
            log_operation("delete_user", self._actor(), f"student={sid}")
            return True, f"User {sid} has been deleted."
        except sqlite3.Error as exc:
            log_error("delete_user", str(exc))
            return False, "A database error occurred while deleting the user."

    def set_privilege(self, student_id, is_admin, actor_id=None):
        """Grant or revoke administrator privileges. Returns (success, message)."""
        sid = str(student_id or "").strip()
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if actor_id is not None and actor_id == sid and not is_admin:
            return False, "You cannot revoke your own administrator privileges."
        currently_admin = int(user.get("IsAdmin") or 0) == 1
        if currently_admin and not is_admin:
            admin_total = db_manager.scalar("SELECT COUNT(*) FROM user WHERE IsAdmin = 1", default=0)
            if admin_total <= 1:
                return False, "At least one administrator must remain in the system."
        rowcount = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (1 if is_admin else 0, sid),
        )
        if rowcount != 1:
            return False, "Permission update failed due to a database error."
        role = "an administrator" if is_admin else "a regular user"
        log_operation("set_privilege", self._actor(), f"student={sid} admin={int(bool(is_admin))}")
        return True, f"User {sid} is now {role}."


user_service = UserService()
