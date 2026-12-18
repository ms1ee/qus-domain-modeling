"""User management: registration, lookup, update, role changes and deletion."""
import re
import sqlite3

from models.user import User
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

HASH_PATTERN = re.compile(r"[0-9a-fA-F]{32}")


def _current_operator():
    # Imported lazily to avoid a circular import with auth_service.
    from services.auth_service import auth_service
    return auth_service.current_user


class UserService:
    def _db_error(self, operation, exc):
        log_error(operation, str(exc))
        return False, "A database error occurred. Please try again later."

    def get_user_by_id(self, student_id):
        if not student_id:
            return None
        rows = db_manager.execute_query(
            "SELECT * FROM user WHERE StudentId = ?", (str(student_id).strip(),))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def _validate_profile(self, student_id, name, tel):
        for ok, message in (validator.validate_student_id(student_id),
                            validator.validate_name(name),
                            validator.validate_tel(tel)):
            if not ok:
                return False, message
        return True, ""

    def _create(self, student_id, name, password_hash, is_admin, tel, operation):
        student_id = str(student_id).strip()
        name = str(name).strip()
        tel = str(tel).strip() if tel else None
        try:
            if self.get_user_by_id(student_id) is not None:
                return False, "Student ID already exists."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (student_id, name, password_hash, int(is_admin), tel))
        except sqlite3.IntegrityError:
            return False, "Student ID already exists."
        except sqlite3.Error as exc:
            return self._db_error(operation, exc)
        log_operation(operation, student_id, f"user {student_id} created (admin={int(is_admin)})")
        return True, f"User '{student_id}' registered successfully."

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        ok, message = self._validate_profile(student_id, name, tel)
        if not ok:
            return False, message
        ok, message = validator.validate_password(password)
        if not ok:
            return False, message
        return self._create(student_id, name, encryptor.md5_hash(password), 0, tel, "REGISTER")

    def import_user(self, student_id, name, password_hash, is_admin=0, tel=None):
        """Create a user from imported data where the password is already an MD5 hash."""
        ok, message = self._validate_profile(student_id, name, tel)
        if not ok:
            return False, message
        if not HASH_PATTERN.fullmatch(str(password_hash or "")):
            return False, "Imported password must be a 32-character MD5 hash."
        return self._create(student_id, name, str(password_hash).lower(),
                            1 if is_admin else 0, tel, "IMPORT_USER")

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact of a user. Returns (success, message)."""
        student_id = str(student_id or "").strip()
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        assignments, params = [], []
        if name:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(name.strip())
        if password:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel:
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(tel.strip())
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(student_id)
        sql = f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?"
        try:
            db_manager.execute_update(sql, tuple(params))
        except sqlite3.Error as exc:
            return self._db_error("UPDATE_USER", exc)
        log_operation("UPDATE_USER", _current_operator(), f"updated user {student_id}")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges. Returns (success, message)."""
        student_id = str(student_id or "").strip()
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        operator = _current_operator()
        if operator is not None and operator.student_id == student_id and not is_admin:
            return False, "You cannot remove your own administrator privileges."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, student_id))
        except sqlite3.Error as exc:
            return self._db_error("SET_ROLE", exc)
        role = "an administrator" if is_admin else "a regular user"
        log_operation("SET_ROLE", operator, f"user {student_id} set to {role}")
        return True, f"User '{student_id}' is now {role}."

    def delete_user(self, student_id):
        """Delete a user and their history. Refused while loans or reservations are active."""
        student_id = str(student_id or "").strip()
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        operator = _current_operator()
        if operator is not None and operator.student_id == student_id:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)", (student_id,)).fetchone()["c"]
                if active:
                    return False, ("User has active loans or reservations. "
                                   "Return books and cancel reservations first.")
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except sqlite3.Error as exc:
            return self._db_error("DELETE_USER", exc)
        log_operation("DELETE_USER", operator, f"deleted user {student_id}")
        return True, f"User '{student_id}' has been deleted."


user_service = UserService()
