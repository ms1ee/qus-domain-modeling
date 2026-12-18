"""User account management: registration, lookup, update, permissions, deletion."""

import sqlite3

from models.user import User
from utils.database import RuleViolation, db_manager, query_on, remove_from_queue, update_on
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


class UserService:
    """Operations on the ``user`` table. Permission checks happen in the menus."""

    def __init__(self, db=None):
        self.db = db or db_manager

    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        rows = self.db.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self) -> list:
        rows = self.db.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def count_admins(self) -> int:
        rows = self.db.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return int(rows[0]["c"]) if rows else 0

    def create_user(self, student_id, name, password, tel=None, is_admin=False):
        sid = _clean(student_id)
        nm = _clean(name)
        tel_text = _clean(tel)
        for ok, message in (
            validator.validate_student_id(sid),
            validator.validate_name(nm),
            validator.validate_password(password),
            validator.validate_tel(tel_text),
        ):
            if not ok:
                return False, message
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' already exists."
        saved = self.db.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
            (sid, nm, encryptor.md5_hash(password), 1 if is_admin else 0, tel_text or None),
        )
        if not saved:
            return False, "Could not save the user due to a database error."
        log_operation("create user", sid, f"name={nm}, admin={bool(is_admin)}")
        return True, f"User '{sid}' ({nm}) created successfully."

    def register_user(self, student_id, name, password, tel=None):
        ok, message = self.create_user(student_id, name, password, tel, is_admin=False)
        if ok:
            return True, "Registration successful! You can now log in with your student ID."
        return False, message

    def update_user(self, student_id, name=None, tel=None, password=None):
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments = []
        params = []
        if name is not None:
            nm = _clean(name)
            ok, message = validator.validate_name(nm)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(nm)
        if tel is not None:
            text = _clean(tel)
            ok, message = validator.validate_tel(text)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(text or None)
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        sql = f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?"
        if not self.db.execute_update(sql, tuple(params)):
            return False, DB_ERROR_MESSAGE
        log_operation("update user", sid, "user information modified")
        return True, f"User '{sid}' updated successfully."

    def set_admin_flag(self, student_id, is_admin: bool):
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if not is_admin and user.is_admin and self.count_admins() <= 1:
            return False, "At least one administrator must remain in the system."
        if not self.db.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (1 if is_admin else 0, sid),
        ):
            return False, DB_ERROR_MESSAGE
        log_operation("change permission", sid, f"is_admin={bool(is_admin)}")
        role = "an administrator" if is_admin else "a regular user"
        return True, f"User '{sid}' is now {role}."

    def delete_user(self, student_id):
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if user.is_admin and self.count_admins() <= 1:
            return False, "Cannot delete the last administrator."
        try:
            with self.db.transaction() as conn:
                active = query_on(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )[0]["c"]
                if active:
                    raise RuleViolation(
                        f"User has {active} book(s) on loan. The books must be returned first."
                    )
                reservations = query_on(
                    conn,
                    "SELECT BookId, BookingState FROM user_book "
                    "WHERE StudentId = ? AND BookingState > 0 AND BorrowState = 0",
                    (sid,),
                )
                for entry in reservations:
                    remove_from_queue(conn, entry["BookId"], entry["BookingState"])
                update_on(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                update_on(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
        except RuleViolation as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("delete user", f"{sid}: {exc}")
            return False, DB_ERROR_MESSAGE
        log_operation("delete user", sid, "user account deleted")
        return True, f"User '{sid}' has been deleted."


user_service = UserService()
