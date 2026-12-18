"""User account management."""
import re
import sqlite3

from services.auth_service import auth_service
from services.inventory import renumber_reservation_queue
from utils.database import db_manager, fetch_all_in, fetch_one_in
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."
_MD5_PATTERN = re.compile(r"[0-9a-fA-F]{32}")


def _clean(value):
    return "" if value is None else str(value).strip()


def _clean_optional(value):
    text = _clean(value)
    return text if text else None


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        sid = _clean(student_id)
        name_text = _clean(name)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_name(name_text)
        if not ok:
            return False, err
        ok, err = validator.validate_password(password)
        if not ok:
            return False, err
        tel_text = _clean_optional(tel)
        ok, err = validator.validate_tel(tel_text)
        if not ok:
            return False, err
        return self._insert_user(
            sid, name_text, encryptor.md5_hash(password), tel_text, 0, "REGISTER",
            f"Registration successful! Welcome, {name_text}. Your student ID is {sid}.",
        )

    def create_user_from_import(self, student_id, name, password, tel=None, is_admin=0):
        sid = _clean(student_id)
        name_text = _clean(name)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_name(name_text)
        if not ok:
            return False, err
        pwd = "" if password is None else str(password)
        if _MD5_PATTERN.fullmatch(pwd):
            password_hash = pwd.lower()
        else:
            ok, err = validator.validate_password(pwd)
            if not ok:
                return False, err
            password_hash = encryptor.md5_hash(pwd)
        tel_text = _clean_optional(tel)
        ok, err = validator.validate_tel(tel_text)
        if not ok:
            return False, err
        flag = 1 if str(is_admin).strip().lower() in ("1", "true", "yes", "y", "admin") else 0
        return self._insert_user(sid, name_text, password_hash, tel_text, flag, "IMPORT_USER",
                                 f"User {sid} imported successfully.")

    def _insert_user(self, sid, name, password_hash, tel, is_admin, operation, success_message):
        try:
            with db_manager.transaction() as conn:
                if fetch_one_in(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is not None:
                    return False, "This student ID is already registered."
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    (sid, name, password_hash, is_admin, tel),
                )
        except (sqlite3.Error, OSError) as exc:
            log_error(operation, f"{sid}: {exc}")
            return False, DB_ERROR_MESSAGE
        log_operation(operation, auth_service.operator_id() or sid, f"student_id={sid} admin={is_admin}")
        return True, success_message

    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")

    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")
        return int(rows[0]["c"]) if rows else 0

    def update_user(self, student_id, name=None, tel=None, password=None):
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
        if _clean(tel):
            ok, err = validator.validate_tel(tel)
            if not ok:
                return False, err
            assignments.append("tel = ?")
            params.append(_clean(tel))
        if password is not None and str(password) != "":
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were provided."
        sql = f"UPDATE user SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?"
        if db_manager.execute_update(sql, (*params, sid)) < 0:
            return False, DB_ERROR_MESSAGE
        log_operation("USER_UPDATE", auth_service.operator_id(), f"student_id={sid}")
        return True, f"User {sid} updated successfully."

    def set_user_role(self, student_id, is_admin):
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        flag = 1 if is_admin else 0
        if db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?", (flag, sid)
        ) < 0:
            return False, DB_ERROR_MESSAGE
        role = "an administrator" if flag else "a regular user"
        log_operation("ROLE_CHANGE", auth_service.operator_id(), f"student_id={sid} -> {role}")
        return True, f"User {sid} is now {role}."

    def delete_user(self, student_id):
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                active = fetch_one_in(
                    conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )["c"]
                if active:
                    return False, f"This user still has {active} borrowed book(s). Ask them to return the books first."
                queued_books = [
                    row["BookId"] for row in fetch_all_in(
                        conn, "SELECT DISTINCT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0", (sid,)
                    )
                ]
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
                for book_id in queued_books:
                    renumber_reservation_queue(conn, book_id)
        except (sqlite3.Error, OSError) as exc:
            log_error("USER_DELETE", f"{sid}: {exc}")
            return False, DB_ERROR_MESSAGE
        log_operation("USER_DELETE", auth_service.operator_id(), f"student_id={sid}")
        return True, f"User {sid} has been deleted."
