"""User account management service."""
import sqlite3

from models.user import User
from services.errors import BusinessRuleError
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again."


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


class UserService:
    def get_user_by_id(self, student_id) -> User | None:
        sid = _clean(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self) -> list[User]:
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def register_user(self, student_id, name, password, tel=None) -> tuple[bool, str]:
        """Self-registration: always creates a regular user."""
        return self._create_user(student_id, name, password, tel, False, None)

    def create_user_by_admin(self, student_id, name, password, tel=None,
                             is_admin=False, operator_id=None) -> tuple[bool, str]:
        return self._create_user(student_id, name, password, tel, is_admin, operator_id)

    def _create_user(self, student_id, name, password, tel, is_admin, operator_id) -> tuple[bool, str]:
        sid = _clean(student_id)
        name_text = _clean(name)
        tel_text = _clean(tel)
        for ok, message in (
            validator.validate_student_id(sid),
            validator.validate_name(name_text),
            validator.validate_password(password),
        ):
            if not ok:
                return False, message
        if tel_text:
            ok, message = validator.validate_tel(tel_text)
            if not ok:
                return False, message
        try:
            with db_manager.transaction() as cur:
                cur.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,))
                if cur.fetchone() is not None:
                    raise BusinessRuleError(f"Student ID '{sid}' already exists.")
                cur.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    (sid, name_text, encryptor.md5_hash(password), 1 if is_admin else 0, tel_text or None),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("USER_CREATE", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("USER_CREATE", operator_id or sid,
                      f"Created user {sid} (administrator={bool(is_admin)})")
        return True, f"Registration successful! Welcome, {name_text} (Student ID: {sid})."

    def update_user(self, student_id, name=None, tel=None, password=None,
                    operator_id=None) -> tuple[bool, str]:
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        new_name = user.name if name is None else _clean(name)
        new_tel = user.tel if tel is None else _clean(tel)
        ok, message = validator.validate_name(new_name)
        if not ok:
            return False, message
        if new_tel:
            ok, message = validator.validate_tel(new_tel)
            if not ok:
                return False, message
        new_hash = user.password
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            new_hash = encryptor.md5_hash(password)
        try:
            with db_manager.transaction() as cur:
                cur.execute(
                    "UPDATE user SET Name = ?, tel = ?, Password = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ?",
                    (new_name, new_tel or None, new_hash, user.student_id),
                )
        except sqlite3.Error as exc:
            log_error("USER_UPDATE", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("USER_UPDATE", operator_id or user.student_id, f"Updated user {user.student_id}")
        return True, "User information updated successfully."

    def set_permission(self, student_id, is_admin, operator_id=None) -> tuple[bool, str]:
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        if operator_id and user.student_id == operator_id and not is_admin:
            return False, "You cannot remove your own administrator rights."
        if user.is_administrator == bool(is_admin):
            return True, f"User {user.student_id} already has the role: {user.role}."
        try:
            with db_manager.transaction() as cur:
                cur.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, user.student_id),
                )
        except sqlite3.Error as exc:
            log_error("PERMISSION", str(exc))
            return False, DB_ERROR_MESSAGE
        new_role = "an Administrator" if is_admin else "a Regular User"
        log_operation("PERMISSION_CHANGE", operator_id or user.student_id,
                      f"User {user.student_id} set to {new_role}")
        return True, f"User {user.student_id} is now {new_role}."

    def delete_user(self, student_id, operator_id=None) -> tuple[bool, str]:
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if operator_id and sid == operator_id:
            return False, "You cannot delete your own account while logged in."
        try:
            with db_manager.transaction() as cur:
                cur.execute("SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ?", (sid,))
                if int(cur.fetchone()["c"]) > 0:
                    raise BusinessRuleError("This user has circulation records and cannot be deleted.")
                cur.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("USER_DELETE", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("USER_DELETE", operator_id or sid, f"Deleted user {sid}")
        return True, f"User '{sid}' has been deleted."

    def change_password(self, student_id, old_password, new_password) -> tuple[bool, str]:
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        if user.password != encryptor.md5_hash(old_password or ""):
            return False, "The current password is incorrect."
        ok, message = validator.validate_password(new_password)
        if not ok:
            return False, message
        return self.update_user(user.student_id, password=new_password, operator_id=user.student_id)


user_service = UserService()
