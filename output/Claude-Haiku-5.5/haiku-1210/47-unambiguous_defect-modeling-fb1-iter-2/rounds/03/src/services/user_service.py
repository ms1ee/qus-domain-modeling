"""User account management (registration, lookup, update, deletion, roles)."""
import re
from typing import Optional

from models.entities import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

HASH_PATTERN = re.compile(r"[0-9a-fA-F]{32}")


class UserService:
    """Service methods do not check administrator rights; menus do."""

    def get_user_by_id(self, student_id) -> Optional[User]:
        if not isinstance(student_id, str) or not student_id.strip():
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id.strip(),))
        except DatabaseError as exc:
            log_error("GET_USER", str(exc))
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self) -> list:
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError as exc:
            log_error("LIST_USERS", str(exc))
            return []
        return [User.from_row(row) for row in rows]

    def count_users(self) -> int:
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")
            return int(rows[0]["c"]) if rows else 0
        except DatabaseError:
            return 0

    def create_user(self, student_id, name, password, tel=None, is_admin=0, password_is_hash=False):
        """Create a user. Password is hashed with MD5 unless password_is_hash is True."""
        student_id = (student_id or "").strip() if isinstance(student_id, str) else student_id
        name = name.strip() if isinstance(name, str) else name
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_name(name)
        if not ok:
            return False, msg
        if password_is_hash:
            if not HASH_PATTERN.fullmatch(password or ""):
                return False, "Password hash must be a 32-character MD5 value."
        else:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
        tel_value = None
        if tel not in (None, ""):
            tel = tel.strip()
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            tel_value = tel
        role = 1 if is_admin in (1, True) else 0
        if self.get_user_by_id(student_id) is not None:
            return False, f"Student ID '{student_id}' already exists."
        password_hash = password if password_is_hash else encryptor.md5_hash(password)
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (student_id, name, password_hash, role, tel_value),
            )
        except DatabaseError:
            return False, "The user could not be saved due to a database error."
        log_operation("USER_CREATE", student_id, f"role={role}")
        return True, f"User '{name}' registered successfully. Student ID: {student_id}."

    def register_user(self, student_id, name, password, tel=None):
        """Self-registration: always creates a regular (non-admin) user."""
        return self.create_user(student_id, name, password, tel, is_admin=0)

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None means 'keep current value'."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            name = name.strip()
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(name)
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            tel = tel.strip()
            if tel:
                ok, msg = validator.validate_tel(tel)
                if not ok:
                    return False, msg
            assignments.append("tel = ?")
            params.append(tel or None)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(user.student_id)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
            )
        except DatabaseError:
            return False, "The update failed due to a database error."
        log_operation("USER_UPDATE", user.student_id, "profile updated")
        return True, f"User '{user.student_id}' updated successfully."

    def change_own_password(self, student_id, old_password, new_password):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        if not encryptor.verify(old_password, user.password):
            return False, "The current password is incorrect."
        return self.update_user(student_id, password=new_password)

    def set_admin_role(self, student_id, is_admin: bool):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        role = 1 if is_admin else 0
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (role, user.student_id),
            )
        except DatabaseError:
            return False, "The role could not be changed due to a database error."
        log_operation("USER_ROLE", user.student_id, f"role set to {role}")
        label = "administrator" if role else "regular user"
        return True, f"User '{user.student_id}' is now a {label}."

    def delete_user(self, student_id):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        try:
            active = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                (user.student_id,),
            )
            if active and int(active[0]["c"]) > 0:
                return False, "This user has active loans or reservations. Ask them to return books first."
            db_manager.execute_transaction([
                ("DELETE FROM user_book WHERE StudentId = ?", (user.student_id,)),
                ("DELETE FROM user WHERE StudentId = ?", (user.student_id,)),
            ])
        except DatabaseError:
            return False, "The user could not be deleted due to a database error."
        log_operation("USER_DELETE", user.student_id, "user deleted")
        return True, f"User '{user.student_id}' deleted."


user_service = UserService()
