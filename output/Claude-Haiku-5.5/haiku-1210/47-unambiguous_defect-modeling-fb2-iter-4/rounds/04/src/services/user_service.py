"""User account management (CRUD, roles, MD5 password storage)."""
import sqlite3

from services.auth_service import current_actor
from services.reservation_helper import remove_reservation
from models.user import User
from utils.database import BusinessError, db_manager, fetch_rows
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator

DB_ERROR_MSG = "A database error occurred. Please try again later."


class UserService:
    def get_user_by_id(self, student_id):
        sid = clean_text(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(r) for r in rows]

    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")
        return rows[0]["c"] if rows else 0

    def register_user(self, student_id, name, password, tel=None):
        sid = clean_text(student_id)
        nm = clean_text(name)
        tel_v = clean_text(tel)
        checks = (
            validator.validate_student_id(sid),
            validator.validate_name(nm),
            validator.validate_password(password),
            validator.validate_tel(tel_v),
        )
        for ok, msg in checks:
            if not ok:
                return False, msg
        try:
            with db_manager.transaction() as conn:
                if fetch_rows(conn, "SELECT 1 FROM user WHERE StudentId = ?", (sid,)):
                    raise BusinessError(f"Student ID '{sid}' is already registered.")
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, nm, encryptor.md5_hash(password), tel_v or None),
                )
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("REGISTER", str(exc))
            return False, DB_ERROR_MSG
        log_operation("REGISTER", sid, f"name={nm}")
        return True, f"Registration successful! Welcome, {nm}. Your student ID is {sid}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = clean_text(student_id)
        if not sid:
            return False, "Student ID cannot be empty."
        sets, params = [], []
        if name is not None and clean_text(name):
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            sets.append("Name = ?")
            params.append(clean_text(name))
        if password is not None and str(password) != "":
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            sets.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None and clean_text(tel):
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            sets.append("tel = ?")
            params.append(clean_text(tel))
        if not sets:
            return False, "No changes were provided."
        sets.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            with db_manager.transaction() as conn:
                if not fetch_rows(conn, "SELECT 1 FROM user WHERE StudentId = ?", (sid,)):
                    raise BusinessError(f"User '{sid}' does not exist.")
                conn.execute(f"UPDATE user SET {', '.join(sets)} WHERE StudentId = ?", params)
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("UPDATE_USER", str(exc))
            return False, DB_ERROR_MSG
        log_operation("USER_UPDATE", current_actor(), f"user={sid}")
        return True, f"User '{sid}' updated successfully."

    def set_admin_role(self, student_id, is_admin, acting_student_id=None):
        sid = clean_text(student_id)
        flag = 1 if is_admin else 0
        if not sid:
            return False, "Student ID cannot be empty."
        if acting_student_id == sid and not flag:
            return False, "You cannot remove your own administrator rights."
        try:
            with db_manager.transaction() as conn:
                if not fetch_rows(conn, "SELECT 1 FROM user WHERE StudentId = ?", (sid,)):
                    raise BusinessError(f"User '{sid}' does not exist.")
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (flag, sid),
                )
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("SET_ROLE", str(exc))
            return False, DB_ERROR_MSG
        log_operation("SET_ROLE", acting_student_id or current_actor(), f"user={sid} admin={flag}")
        return True, f"User '{sid}' is now {'an administrator' if flag else 'a regular user'}."

    def delete_user(self, student_id, acting_student_id=None):
        sid = clean_text(student_id)
        if not sid:
            return False, "Student ID cannot be empty."
        if acting_student_id == sid:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                if not fetch_rows(conn, "SELECT 1 FROM user WHERE StudentId = ?", (sid,)):
                    raise BusinessError(f"User '{sid}' does not exist.")
                active = fetch_rows(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )[0]["c"]
                if active:
                    raise BusinessError(f"Cannot delete: user still has {active} unreturned book(s).")
                reserved = fetch_rows(
                    conn,
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid,),
                )
                for row in reserved:
                    remove_reservation(conn, sid, row["BookId"])
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("DELETE_USER", str(exc))
            return False, DB_ERROR_MSG
        log_operation("USER_DELETE", acting_student_id or current_actor(), f"user={sid}")
        return True, f"User '{sid}' and their circulation records were deleted."


user_service = UserService()
