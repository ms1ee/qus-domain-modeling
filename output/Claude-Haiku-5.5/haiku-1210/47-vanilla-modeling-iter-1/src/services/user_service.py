"""User account management (registration, query, update, permissions, deletion)."""
import sqlite3
from datetime import datetime

from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD
from utils.database import db_manager, fetch_all
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator

DB_ERROR_MSG = "A database error occurred. Please try again later."


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _actor():
    # Local import avoids a circular dependency (auth_service -> ... -> user_service).
    from services.auth_service import auth_service
    return auth_service.actor_id()


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        sid = (student_id or "").strip()
        name = (name or "").strip()
        tel = (tel or "").strip() or None
        checks = [
            validator.validate_student_id(sid),
            validator.validate_name(name),
            validator.validate_password(password),
        ]
        if tel is not None:
            checks.append(validator.validate_tel(tel))
        for ok, msg in checks:
            if not ok:
                return False, msg
        try:
            if self.get_user_by_id(sid) is not None:
                return False, "This student ID is already registered."
            now = now_str()
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime) "
                "VALUES (?, ?, ?, 0, ?, ?, ?)",
                (sid, name, encryptor.md5_hash(password), tel, now, now),
            )
        except sqlite3.IntegrityError:
            return False, "This student ID is already registered."
        except sqlite3.Error as exc:
            log_error("register_user", str(exc))
            return False, DB_ERROR_MSG
        log_operation("register_user", sid, "new account registered")
        return True, f"Registration successful! Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        """Return the user record as a dict, or None."""
        sid = (student_id or "").strip()
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except sqlite3.Error:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except sqlite3.Error:
            return []

    def count_users(self):
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"])
        except (sqlite3.Error, IndexError, KeyError):
            return 0

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update name, contact and/or password. None means 'keep'. Returns (success, message)."""
        sid = (student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        sets, params = [], []
        if name is not None:
            name = name.strip()
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            sets.append("Name = ?")
            params.append(name)
        if tel is not None:
            tel = tel.strip()
            if tel:
                ok, msg = validator.validate_tel(tel)
                if not ok:
                    return False, msg
            sets.append("tel = ?")
            params.append(tel or None)
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            sets.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not sets:
            return False, "No changes were provided."
        sets.append("UpdateTime = ?")
        params.extend([now_str(), sid])
        try:
            db_manager.execute_update(f"UPDATE user SET {', '.join(sets)} WHERE StudentId = ?", params)
        except sqlite3.Error as exc:
            log_error("update_user", str(exc))
            return False, DB_ERROR_MSG
        log_operation("update_user", _actor(), f"updated account {sid}")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant (True) or revoke (False) administrator privileges. Returns (success, message)."""
        sid = (student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = ? WHERE StudentId = ?",
                (1 if is_admin else 0, now_str(), sid),
            )
        except sqlite3.Error as exc:
            log_error("set_user_role", str(exc))
            return False, DB_ERROR_MSG
        role = "Administrator" if is_admin else "Regular user"
        log_operation("change_permission", _actor(), f"set {sid} role to {role}")
        return True, f"Permission updated: {sid} is now a {role}."

    def delete_user(self, student_id):
        """Delete a user and their circulation records. Blocked while books are on loan."""
        sid = (student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                active = fetch_all(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )[0]["c"]
                if active:
                    return False, "This user still has borrowed books. Ask them to return them first."
                reservations = fetch_all(
                    conn,
                    "SELECT BookId, BookingState FROM user_book WHERE StudentId = ? AND BookingState > 0",
                    (sid,),
                )
                for res in reservations:
                    conn.execute(
                        "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?",
                        (res["BookId"],),
                    )
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BookingState > ?",
                        (res["BookId"], res["BookingState"]),
                    )
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except sqlite3.Error as exc:
            log_error("delete_user", str(exc))
            return False, DB_ERROR_MSG
        log_operation("delete_user", _actor(), f"deleted account {sid}")
        return True, f"User {sid} has been deleted."

    def ensure_default_admin(self):
        """Create the initial administrator account when none exists. Returns True on success."""
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
            if rows and rows[0]["c"] > 0:
                return True
            now = now_str()
            db_manager.execute_update(
                "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime) "
                "VALUES (?, ?, ?, 1, NULL, ?, ?)",
                (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD), now, now),
            )
            log_system_event("default_admin", "default administrator account ensured; change its password")
            return True
        except sqlite3.Error as exc:
            log_error("ensure_default_admin", str(exc))
            return False


user_service = UserService()
