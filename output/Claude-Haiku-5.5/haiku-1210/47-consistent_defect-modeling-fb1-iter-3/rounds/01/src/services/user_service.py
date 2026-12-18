"""User account management (CRUD, registration, roles)."""
import sqlite3

from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


class UserService:
    """Business operations on the user table. Permission checks are done by the menus."""

    def register_user(self, student_id, name, password, tel=None):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_name(name)
        if not ok:
            return False, msg
        ok, msg = validator.validate_password(password)
        if not ok:
            return False, msg
        tel_value = None
        if tel is not None and str(tel).strip() != "":
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            tel_value = str(tel).strip()
        sid = str(student_id).strip()
        name_value = str(name).strip()
        if self.get_user_by_id(sid) is not None:
            return False, "This student ID is already registered."
        try:
            with db_manager.transaction() as conn:
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, name_value, encryptor.md5_hash(password), tel_value),
                )
        except sqlite3.IntegrityError:
            return False, "This student ID is already registered."
        except sqlite3.Error as exc:
            log_error("USER_REGISTER", str(exc))
            return False, "Registration failed because of a database error."
        log_operation("USER_REGISTER", sid, "new regular user registered")
        return True, f"Registration successful! Welcome, {name_value}. Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        if student_id is None or str(student_id).strip() == "":
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (str(student_id).strip(),))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
        )

    def get_user_count(self) -> int:
        return db_manager.execute_scalar("SELECT COUNT(*) FROM user")

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update fields that are not None. tel == '' clears the contact."""
        sid = str(student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        updates, params = [], []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            updates.append("Name = ?")
            params.append(str(name).strip())
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            updates.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            if str(tel).strip() == "":
                updates.append("tel = NULL")
            else:
                ok, msg = validator.validate_tel(tel)
                if not ok:
                    return False, msg
                updates.append("tel = ?")
                params.append(str(tel).strip())
        if not updates:
            return False, "No changes were provided."
        updates.append("UpdateTime = CURRENT_TIMESTAMP")
        try:
            with db_manager.transaction() as conn:
                conn.execute(f"UPDATE user SET {', '.join(updates)} WHERE StudentId = ?", params + [sid])
        except sqlite3.Error as exc:
            log_error("USER_UPDATE", str(exc))
            return False, "Update failed because of a database error."
        log_operation("USER_UPDATE", sid, "user information modified")
        return True, "User information updated successfully."

    def delete_user(self, student_id):
        sid = str(student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        active = db_manager.execute_scalar(
            "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
            (sid,),
        )
        if active:
            return False, "This user still has active loans or reservations and cannot be deleted."
        try:
            with db_manager.transaction() as conn:
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except sqlite3.Error as exc:
            log_error("USER_DELETE", str(exc))
            return False, "Deletion failed because of a database error."
        log_operation("USER_DELETE", sid, "user account deleted")
        return True, f"User {sid} has been deleted."

    def set_admin_flag(self, student_id, is_admin: bool):
        sid = str(student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, sid),
                )
        except sqlite3.Error as exc:
            log_error("USER_ROLE", str(exc))
            return False, "Role change failed because of a database error."
        role = "administrator" if is_admin else "regular user"
        log_operation("USER_ROLE_CHANGE", sid, f"role changed to {role}")
        return True, f"User {sid} is now a {role}."


user_service = UserService()
