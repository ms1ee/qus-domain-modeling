"""User management service: registration, CRUD and roles."""
import sqlite3

from models.user import User
from services.queue_helper import renumber_queue
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    """Business logic for user accounts. Permission checks are done by the menus."""

    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")
        return rows[0]["c"] if rows else 0

    def count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return rows[0]["c"] if rows else 0

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        return self.create_user(student_id, name, password, tel=tel, is_admin=0)

    def create_user(self, student_id, name, password, tel=None, is_admin=0):
        """Create a user with an explicit role. Returns (bool success, str message)."""
        sid = _clean(student_id)
        uname = _clean(name)
        contact = _clean(tel) or None
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_name(uname)
        if not ok:
            return False, msg
        ok, msg = validator.validate_password(password)
        if not ok:
            return False, msg
        ok, msg = validator.validate_tel(contact or "")
        if not ok:
            return False, msg
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, uname, encryptor.md5_hash(password), 1 if is_admin else 0, contact),
            )
        except sqlite3.IntegrityError:
            return False, f"Student ID '{sid}' already exists."
        except Exception as exc:
            log_error("create_user", str(exc))
            return False, "Registration failed due to a database error. Please try again."
        log_operation("REGISTER", sid, f"name={uname} admin={1 if is_admin else 0}")
        return True, f"Registration successful! User '{uname}' (Student ID: {sid}) has been saved."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None means unchanged."""
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(_clean(name))
        if password is not None and str(password) != "":
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            contact = _clean(tel)
            ok, msg = validator.validate_tel(contact)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(contact or None)
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", params)
        except Exception as exc:
            log_error("update_user", str(exc))
            return False, "Update failed due to a database error."
        log_operation("UPDATE_USER", sid, "user information updated")
        return True, f"User '{sid}' information updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator rights. Returns (bool, str)."""
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if not is_admin and user.is_administrator and self.count_admins() <= 1:
            return False, "Cannot revoke the last administrator account."
        new_flag = 1 if is_admin else 0
        if user.is_admin == new_flag:
            return False, f"User '{sid}' already has the role {user.role_name}."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (new_flag, sid))
        except Exception as exc:
            log_error("set_user_role", str(exc))
            return False, "Permission change failed due to a database error."
        log_operation("SET_ROLE", sid, f"admin={new_flag}")
        role = "Administrator" if new_flag else "Regular user"
        return True, f"User '{sid}' is now a {role}."

    def delete_user(self, student_id):
        """Delete a user. Refused while the user has books on loan."""
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if user.is_administrator and self.count_admins() <= 1:
            return False, "Cannot delete the last administrator account."
        try:
            with db_manager.transaction() as conn:
                loans = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,)).fetchone()["c"]
                if loans:
                    return False, (f"Cannot delete user: {loans} book(s) are still on loan. "
                                   "Return them first.")
                pending_books = [row["BookId"] for row in conn.execute(
                    "SELECT DISTINCT BookId FROM user_book WHERE StudentId = ? "
                    "AND BorrowState = 0 AND ReturnTime IS NULL AND BookingState > 0",
                    (sid,)).fetchall()]
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
                for book_id in pending_books:
                    renumber_queue(conn, book_id)
        except Exception as exc:
            log_error("delete_user", str(exc))
            return False, "Failed to delete the user due to a database error."
        log_operation("DELETE_USER", sid, "user and related records removed")
        return True, f"User '{sid}' has been deleted."


user_service = UserService()
