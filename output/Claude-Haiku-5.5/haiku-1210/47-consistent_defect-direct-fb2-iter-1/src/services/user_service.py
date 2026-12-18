"""User account management (CRUD, registration, privilege settings)."""
import sqlite3

from services.context import current_actor
from utils.database import db_manager, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


class UserService:
    def get_user_by_id(self, student_id):
        sid = str(student_id or "").strip()
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId")

    def register_user(self, student_id, name, password, tel=None):
        sid = str(student_id or "").strip()
        name_clean = str(name or "").strip()
        tel_clean = str(tel or "").strip() or None

        for ok, message in (validator.validate_student_id(sid),
                            validator.validate_name(name_clean),
                            validator.validate_password(password)):
            if not ok:
                return False, message
        if tel_clean is not None:
            ok, message = validator.validate_tel(tel_clean)
            if not ok:
                return False, message

        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is not None:
                    return False, f"Student ID {sid} is already registered."
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, name_clean, encryptor.md5_hash(password), tel_clean))
        except sqlite3.Error as exc:
            log_error("register user", f"{sid}: {exc}")
            return False, DB_ERROR_MESSAGE

        log_operation("register user", current_actor(), f"created user {sid}")
        return True, f"Registration successful! Student ID: {sid}, Name: {name_clean}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None keeps a field; an empty tel clears it."""
        sid = str(student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, f"User {sid} not found."

        assignments, params = [], []
        if name is not None:
            name_clean = name.strip()
            ok, message = validator.validate_name(name_clean)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(name_clean)
        if password is not None and password != "":
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            tel_clean = tel.strip()
            if tel_clean != "":
                ok, message = validator.validate_tel(tel_clean)
                if not ok:
                    return False, message
            assignments.append("tel = ?")
            params.append(tel_clean or None)

        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        try:
            with db_manager.transaction() as conn:
                conn.execute(f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                             params + [sid])
        except sqlite3.Error as exc:
            log_error("update user", f"{sid}: {exc}")
            return False, DB_ERROR_MESSAGE

        log_operation("update user", current_actor(), f"updated user {sid}")
        return True, f"User {sid} updated successfully."

    def delete_user(self, student_id):
        sid = str(student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, f"User {sid} not found."
        try:
            with db_manager.transaction() as conn:
                active = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,))["cnt"]
                if active:
                    return False, f"User {sid} still has active loans or reservations and cannot be deleted."
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except sqlite3.Error as exc:
            log_error("delete user", f"{sid}: {exc}")
            return False, DB_ERROR_MESSAGE

        log_operation("delete user", current_actor(), f"deleted user {sid}")
        return True, f"User {sid} has been deleted."

    def set_admin_flag(self, student_id, is_admin):
        sid = str(student_id or "").strip()
        value = 1 if is_admin else 0
        try:
            with db_manager.transaction() as conn:
                target = fetch_one(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if target is None:
                    return False, f"User {sid} not found."
                if value == 0 and int(target["IsAdmin"] or 0) == 1:
                    admin_count = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")["cnt"]
                    if admin_count <= 1:
                        return False, "The last administrator cannot be demoted."
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (value, sid))
        except sqlite3.Error as exc:
            log_error("change privilege", f"{sid}: {exc}")
            return False, DB_ERROR_MESSAGE

        role = "an administrator" if value else "a regular user"
        log_operation("change privilege", current_actor(), f"user {sid} set to {role}")
        return True, f"User {sid} is now {role}."


user_service = UserService()
