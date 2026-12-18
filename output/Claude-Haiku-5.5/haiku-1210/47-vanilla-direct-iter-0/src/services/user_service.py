"""User account management: registration, CRUD and role (permission) settings."""

import re
from typing import Optional, Tuple

from services.auth_service import auth_service
from services.common import actor_id, clean, first_error
from utils.database import DatabaseError, TransactionAbort, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

HASH_RE = re.compile(r"^[0-9a-f]{32}$")


class UserService:
    """CRUD operations on user accounts. Permission checks are performed by the menus."""

    def _create_user(self, student_id, name, password_hash, tel, is_admin) -> Tuple[bool, str]:
        try:
            with db_manager.transaction() as conn:
                if db_manager.query_on(conn, "SELECT 1 FROM user WHERE StudentId = ?", (student_id,)):
                    raise TransactionAbort(f"Student ID '{student_id}' already exists.")
                db_manager.update_on(
                    conn,
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    (student_id, name, password_hash, 1 if is_admin else 0, tel),
                )
        except (TransactionAbort, DatabaseError) as exc:
            return False, str(exc)
        log_operation("USER_CREATE", actor_id(), f"Created user {student_id} (admin={bool(is_admin)})")
        return True, f"User '{name}' (ID: {student_id}) registered successfully."

    def register_user(self, student_id, name, password, tel=None) -> Tuple[bool, str]:
        """Register a regular user. The password is stored as an MD5 hash."""
        student_id = clean(student_id)
        name = clean(name)
        tel = clean(tel) or None
        error = first_error(
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        )
        if error:
            return False, error
        return self._create_user(student_id, name, encryptor.md5_hash(password), tel, False)

    def import_user(self, student_id, name, password, tel=None, is_admin=False,
                    password_is_hash=False) -> Tuple[bool, str]:
        """Create a user from imported data. The password may already be an MD5 hash."""
        student_id = clean(student_id)
        name = clean(name)
        tel = clean(tel) or None
        error = first_error(
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_tel(tel),
        )
        if error:
            return False, error
        if password_is_hash:
            password_hash = str(password).strip().lower()
            if not HASH_RE.match(password_hash):
                return False, "Password hash must be a 32-character hexadecimal MD5 digest."
        else:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            password_hash = encryptor.md5_hash(password)
        return self._create_user(student_id, name, password_hash, tel, is_admin)

    def get_user_by_id(self, student_id) -> Optional[dict]:
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (clean(student_id),))
        return rows[0] if rows else None

    def get_all_users(self) -> list:
        return db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")

    def update_user(self, student_id, name=None, tel=None, password=None) -> Tuple[bool, str]:
        """Update selected fields. Parameters left as None are not changed."""
        student_id = clean(student_id)
        assignments, params = [], []
        if name is not None:
            name = clean(name)
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            assignments.append("Name = ?")
            params.append(name)
        if tel is not None:
            tel = clean(tel) or None
            ok, err = validator.validate_tel(tel)
            if not ok:
                return False, err
            assignments.append("tel = ?")
            params.append(tel)
        if password is not None:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        try:
            with db_manager.transaction() as conn:
                if not db_manager.query_on(conn, "SELECT 1 FROM user WHERE StudentId = ?", (student_id,)):
                    raise TransactionAbort("User not found.")
                db_manager.update_on(
                    conn,
                    f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                    tuple(params + [student_id]),
                )
        except (TransactionAbort, DatabaseError) as exc:
            return False, str(exc)
        log_operation("USER_UPDATE", actor_id(), f"Updated user {student_id}")
        return True, "User information updated successfully."

    @staticmethod
    def _admin_count(conn) -> int:
        return db_manager.query_on(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")[0]["cnt"]

    def set_user_role(self, student_id, is_admin: bool) -> Tuple[bool, str]:
        """Grant or revoke administrator privileges."""
        student_id = clean(student_id)
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if not rows:
                    raise TransactionAbort("User not found.")
                currently_admin = int(rows[0]["IsAdmin"] or 0) == 1
                if currently_admin == bool(is_admin):
                    state = "an administrator" if currently_admin else "a regular user"
                    raise TransactionAbort(f"User '{student_id}' is already {state}.")
                if currently_admin and self._admin_count(conn) <= 1:
                    raise TransactionAbort("Cannot remove the last administrator.")
                db_manager.update_on(
                    conn,
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, student_id),
                )
        except (TransactionAbort, DatabaseError) as exc:
            return False, str(exc)
        log_operation("USER_ROLE", actor_id(), f"Set admin={bool(is_admin)} for {student_id}")
        return True, f"User '{student_id}' is now {'an administrator' if is_admin else 'a regular user'}."

    def delete_user(self, student_id) -> Tuple[bool, str]:
        """Delete a user. Users with loan or reservation records cannot be deleted."""
        student_id = clean(student_id)
        current = auth_service.current_user
        if current is not None and current["StudentId"] == student_id:
            return False, "You cannot delete the account you are currently logged in with."
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if not rows:
                    raise TransactionAbort("User not found.")
                records = db_manager.query_on(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ?", (student_id,)
                )[0]["cnt"]
                if records:
                    raise TransactionAbort("Cannot delete: this user has loan or reservation records.")
                if int(rows[0]["IsAdmin"] or 0) == 1 and self._admin_count(conn) <= 1:
                    raise TransactionAbort("Cannot delete the last administrator.")
                db_manager.update_on(conn, "DELETE FROM user WHERE StudentId = ?", (student_id,))
        except (TransactionAbort, DatabaseError) as exc:
            return False, str(exc)
        log_operation("USER_DELETE", actor_id(), f"Deleted user {student_id}")
        return True, f"User '{student_id}' deleted successfully."


user_service = UserService()
