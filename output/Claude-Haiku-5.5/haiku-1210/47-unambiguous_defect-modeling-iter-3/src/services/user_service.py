"""User account management: registration, updates, permissions and deletion."""
import re
import sqlite3

from models.entities import User
from services.auth_service import auth_service
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR = "Database error: the change was not saved. Please try again."
_MD5_PATTERN = re.compile(r"[0-9a-fA-F]{32}")


class UserService:
    @staticmethod
    def _clean(value) -> str:
        return "" if value is None else str(value).strip()

    def get_user_by_id(self, student_id):
        sid = self._clean(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def count_admins(self) -> int:
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return int(rows[0]["c"]) if rows else 0

    def _write(self, sql, params, operation) -> bool:
        try:
            with db_manager.transaction() as conn:
                db_manager.run(conn, sql, params)
            return True
        except sqlite3.Error as exc:
            log_error(operation, str(exc))
            return False

    def create_user(self, student_id, name, password, tel=None, is_admin=False,
                    password_is_hash=False):
        sid = self._clean(student_id)
        nm = self._clean(name)
        tl = self._clean(tel) or None
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        ok, error = validator.validate_name(nm)
        if not ok:
            return False, error
        if password_is_hash:
            if not _MD5_PATTERN.fullmatch(str(password or "")):
                return False, "Password hash must be a 32-character MD5 hexadecimal string."
            pw_hash = str(password).lower()
        else:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            pw_hash = encryptor.md5_hash(password)
        ok, error = validator.validate_tel(tl)
        if not ok:
            return False, error
        flag = 1 if is_admin else 0
        try:
            with db_manager.transaction() as conn:
                if db_manager.fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?",
                                        (sid,)):
                    return False, f"Student ID {sid} is already registered."
                db_manager.run(
                    conn,
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel, CreateTime, "
                    "UpdateTime) VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                    (sid, nm, pw_hash, flag, tl))
        except sqlite3.Error as exc:
            log_error("create user", f"{sid}: {exc}")
            return False, DB_ERROR
        role = "administrator" if flag else "regular user"
        log_operation("create user", auth_service.actor_id(), f"student_id={sid} role={role}")
        return True, f"User {sid} ({nm}) created as {role}."

    def register_user(self, student_id, name, password, tel=None):
        ok, message = self.create_user(student_id, name, password, tel=tel, is_admin=False)
        if ok:
            return True, (f"Registration successful! Welcome, {self._clean(name)}. "
                          f"Your student ID is {self._clean(student_id)}.")
        return False, message

    def update_user(self, student_id, name=None, tel=None):
        sid = self._clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            nm = self._clean(name)
            ok, error = validator.validate_name(nm)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(nm)
        if tel is not None:
            tl = self._clean(tel)
            ok, error = validator.validate_tel(tl)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(tl or None)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        if not self._write(f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                           params, "update user"):
            return False, DB_ERROR
        log_operation("update user", auth_service.actor_id(), f"student_id={sid}")
        return True, f"User {sid} updated successfully."

    def reset_password(self, student_id, new_password):
        sid = self._clean(student_id)
        ok, error = validator.validate_password(new_password)
        if not ok:
            return False, error
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        if not self._write("UPDATE user SET Password = ?, UpdateTime = CURRENT_TIMESTAMP "
                           "WHERE StudentId = ?", (encryptor.md5_hash(new_password), sid),
                           "reset password"):
            return False, DB_ERROR
        log_operation("reset password", auth_service.actor_id(), f"student_id={sid}")
        return True, f"Password for user {sid} has been reset."

    def set_permission(self, student_id, is_admin):
        sid = self._clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        actor = auth_service.current_user
        if actor is not None and actor.student_id == sid:
            return False, "You cannot change your own permission level."
        if not is_admin and user.is_administrator and self.count_admins() <= 1:
            return False, "At least one administrator must remain in the system."
        if user.is_administrator == bool(is_admin):
            return True, f"User {sid} already has that permission level."
        if not self._write("UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP "
                           "WHERE StudentId = ?", (1 if is_admin else 0, sid), "set permission"):
            return False, DB_ERROR
        level = "administrator" if is_admin else "regular user"
        log_operation("set permission", auth_service.actor_id(), f"student_id={sid} level={level}")
        return True, f"User {sid} is now a {level}."

    def delete_user(self, student_id):
        sid = self._clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        actor = auth_service.current_user
        if actor is not None and actor.student_id == sid:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                active = db_manager.fetch_one(
                    conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,))
                if active and int(active["c"]) > 0:
                    return False, "This user still has borrowed books. They must return them first."
                reservations = db_manager.fetch_all(
                    conn, "SELECT BookId, BookingState FROM user_book WHERE StudentId = ? "
                          "AND BookingState > 0", (sid,))
                for row in reservations:
                    db_manager.run(conn, "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) "
                                         "WHERE BookId = ?", (row["BookId"],))
                    db_manager.run(conn, "UPDATE user_book SET BookingState = BookingState - 1 "
                                         "WHERE BookId = ? AND BookingState > ?",
                                   (row["BookId"], row["BookingState"]))
                db_manager.run(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                db_manager.run(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
        except sqlite3.Error as exc:
            log_error("delete user", f"{sid}: {exc}")
            return False, DB_ERROR
        log_operation("delete user", auth_service.actor_id(), f"student_id={sid}")
        return True, f"User {sid} has been deleted."


user_service = UserService()
