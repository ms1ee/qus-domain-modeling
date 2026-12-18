"""User account management (service layer; menus enforce administrator permission)."""
import sqlite3  # noqa: F401  (kept for clarity of error handling expectations)

from models.user import User
from utils.database import DB_ERROR_MESSAGE, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        sid = clean_text(student_id)
        name_clean = clean_text(name)
        tel_clean = clean_text(tel)
        checks = [
            validator.validate_student_id(sid),
            validator.validate_name(name_clean),
            validator.validate_password(password),
            validator.validate_tel(tel_clean),
        ]
        for ok, msg in checks:
            if not ok:
                return False, msg
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."
        saved = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (sid, name_clean, encryptor.md5_hash(password), tel_clean or None),
        )
        if not saved:
            return False, "Registration failed. Please try again."
        log_operation("REGISTER", sid, f"name={name_clean}")
        return True, f"Registration successful! Student ID: {sid}, Name: {name_clean}. Please log in."

    def get_user_by_id(self, student_id):
        sid = clean_text(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update profile fields; None or empty values keep the current value."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        new_name, new_hash, new_tel = user.name, user.password, user.tel
        name_clean = clean_text(name)
        if name_clean:
            ok, msg = validator.validate_name(name_clean)
            if not ok:
                return False, msg
            new_name = name_clean
        if password:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            new_hash = encryptor.md5_hash(password)
        tel_clean = clean_text(tel)
        if tel_clean:
            ok, msg = validator.validate_tel(tel_clean)
            if not ok:
                return False, msg
            new_tel = tel_clean
        saved = db_manager.execute_update(
            "UPDATE user SET Name = ?, Password = ?, tel = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (new_name, new_hash, new_tel, user.student_id),
        )
        if not saved:
            return False, DB_ERROR_MESSAGE
        log_operation("USER_UPDATE", user.student_id, "profile updated")
        return True, "User information updated successfully."

    def delete_user(self, student_id):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (user.student_id,),
                ).fetchone()["c"]
                if active:
                    return False, f"User has {active} active loan(s) or reservation(s). Clear them before deleting."
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (user.student_id,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (user.student_id,))
        except sqlite3.Error as exc:
            log_error("USER_DELETE", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("USER_DELETE", user.student_id, "account deleted")
        return True, f"User {user.student_id} has been deleted."

    def set_admin_flag(self, student_id, is_admin):
        """Grant (True) or revoke (False) administrator privileges."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        target = bool(is_admin)
        if user.is_admin_user == target:
            return True, f"No change: {user.student_id} is already {user.role_name}."
        saved = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (1 if target else 0, user.student_id),
        )
        if not saved:
            return False, DB_ERROR_MESSAGE
        role = "Administrator" if target else "Regular User"
        log_operation("ROLE_CHANGE", user.student_id, f"new_role={role}")
        return True, f"{user.student_id} is now a {role}."


user_service = UserService()
