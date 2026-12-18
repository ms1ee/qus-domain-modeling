"""User management service."""
import sqlite3

from utils.database import db_manager, query_in
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        student_id = "" if student_id is None else str(student_id).strip()
        name = "" if name is None else str(name).strip()
        tel = None if tel is None or str(tel).strip() == "" else str(tel).strip()

        ok, err = validator.validate_student_id(student_id)
        if not ok:
            return False, err
        ok, err = validator.validate_name(name)
        if not ok:
            return False, err
        ok, err = validator.validate_password(password)
        if not ok:
            return False, err
        ok, err = validator.validate_tel(tel, required=False)
        if not ok:
            return False, err

        try:
            with db_manager.transaction() as conn:
                if query_in(conn, "SELECT 1 FROM user WHERE StudentId = ?", (student_id,)):
                    return False, f"Student ID {student_id} is already registered."
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (student_id, name, encryptor.md5_hash(password), tel),
                )
        except sqlite3.Error as exc:
            log_error("register_user", str(exc))
            return False, "Registration failed due to a database error. Please try again."

        log_operation("register_user", student_id, "New user registered")
        return True, "Registration successful! Your account has been saved."

    def get_user_by_id(self, student_id):
        if student_id is None:
            return None
        rows = db_manager.execute_query(
            "SELECT * FROM user WHERE StudentId = ?", (str(student_id).strip(),)
        )
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")

    def update_user(self, student_id, name=None, password=None, tel=None):
        student_id = "" if student_id is None else str(student_id).strip()
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."

        assignments, params = [], []
        if name not in (None, ""):
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if password not in (None, ""):
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel not in (None, ""):
            ok, err = validator.validate_tel(tel, required=False)
            if not ok:
                return False, err
            assignments.append("tel = ?")
            params.append(str(tel).strip())
        if not assignments:
            return False, "No changes were provided."

        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(student_id)
        rows = db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", params
        )
        if rows != 1:
            return False, "Update failed due to a database error."
        log_operation("update_user", student_id, "User information modified")
        return True, "User information updated successfully."

    def set_permission(self, student_id, is_admin):
        """Set the privilege level: is_admin True -> administrator, False -> regular user."""
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        rows = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (1 if is_admin else 0, str(student_id).strip()),
        )
        if rows != 1:
            return False, "Permission update failed due to a database error."
        role = "administrator" if is_admin else "regular user"
        log_operation("set_permission", str(student_id), f"Privilege set to {role}")
        return True, f"User {student_id} is now a {role}."

    def delete_user(self, student_id):
        student_id = "" if student_id is None else str(student_id).strip()
        try:
            with db_manager.transaction() as conn:
                if not query_in(conn, "SELECT 1 FROM user WHERE StudentId = ?", (student_id,)):
                    return False, "User not found."
                active = query_in(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (student_id,),
                )[0]["c"]
                if active:
                    return False, "User has active loans or reservations and cannot be deleted."
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except sqlite3.Error as exc:
            log_error("delete_user", str(exc))
            return False, "Deletion failed due to a database error."
        log_operation("delete_user", student_id, "User account deleted")
        return True, f"User {student_id} deleted."


user_service = UserService()
