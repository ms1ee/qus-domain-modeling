"""User account management: registration, lookup, profile updates, roles and deletion."""
from typing import Optional

from models.entities import User
from services.service_errors import BusinessRuleError
from utils.database import db_manager, DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator, first_error


def _clean(value) -> Optional[str]:
    return None if value is None else str(value).strip()


class UserService:
    """Operations on the user table. Permission checks are performed by the menus."""

    def __init__(self, db=None):
        self._db = db or db_manager

    def user_exists(self, student_id) -> bool:
        return self.get_user_by_id(student_id) is not None

    def get_user_by_id(self, student_id) -> Optional[User]:
        sid = _clean(student_id)
        if not sid:
            return None
        try:
            rows = self._db.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self) -> list:
        try:
            rows = self._db.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        sid = _clean(student_id)
        nm = _clean(name)
        tl = _clean(tel) or None
        error = first_error(
            validator.validate_student_id(sid),
            validator.validate_name(nm),
            validator.validate_password(password),
            validator.validate_tel(tl),
        )
        if error:
            return False, error
        try:
            with self._db.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone():
                    raise BusinessRuleError(f"Student ID '{sid}' is already registered.")
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, nm, encryptor.md5_hash(password), tl),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("register_user", str(exc))
            return False, "Registration failed because of a database error. Please try again later."
        log_operation("REGISTER", sid, "new regular user account")
        return True, f"Registration successful! Student ID {sid} ({nm}) has been saved."

    def create_user(self, student_id, name, password, tel=None, is_admin=False):
        """Administrator operation: create a user and optionally grant the administrator role."""
        ok, message = self.register_user(student_id, name, password, tel)
        if not ok or not is_admin:
            return ok, message
        role_ok, role_message = self.set_user_role(student_id, True)
        if role_ok:
            return True, message + " Administrator role granted."
        return False, f"{message} However, granting the role failed: {role_message}"

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update profile fields. None keeps a field; an empty tel clears it."""
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        updates, params = [], []
        checks = []
        if name is not None:
            checks.append(validator.validate_name(name))
        if password:
            checks.append(validator.validate_password(password))
        if tel is not None:
            checks.append(validator.validate_tel(tel))
        error = first_error(*checks)
        if error:
            return False, error
        if name is not None:
            updates.append("Name = ?")
            params.append(_clean(name))
        if password:
            updates.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            updates.append("tel = ?")
            params.append(_clean(tel) or None)
        if not updates:
            return False, "No changes were provided."
        updates.append("UpdateTime = CURRENT_TIMESTAMP")
        try:
            self._db.execute_update(
                f"UPDATE user SET {', '.join(updates)} WHERE StudentId = ?", tuple(params + [sid])
            )
        except DatabaseError as exc:
            log_error("update_user", str(exc))
            return False, "Update failed because of a database error."
        log_operation("UPDATE_USER", sid, "profile updated")
        return True, f"User {sid} updated successfully."

    @staticmethod
    def _admin_count(conn) -> int:
        return conn.execute("SELECT COUNT(*) FROM user WHERE IsAdmin = 1").fetchone()[0]

    def set_user_role(self, student_id, is_admin: bool):
        """Change the privilege level of a user (administrator or regular user)."""
        sid = _clean(student_id)
        try:
            with self._db.transaction() as conn:
                row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    raise BusinessRuleError("User not found.")
                if not is_admin and row["IsAdmin"] and self._admin_count(conn) <= 1:
                    raise BusinessRuleError("Cannot remove the administrator role from the last administrator.")
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, sid),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("set_user_role", str(exc))
            return False, "Permission change failed because of a database error."
        role = "administrator" if is_admin else "regular user"
        log_operation("SET_ROLE", sid, f"role set to {role}")
        return True, f"User {sid} is now a {role}."

    def delete_user(self, student_id):
        """Delete a user with no active loans or reservations. Returned loan history is removed with the account."""
        sid = _clean(student_id)
        try:
            with self._db.transaction() as conn:
                row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    raise BusinessRuleError("User not found.")
                open_items = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                ).fetchone()[0]
                if open_items:
                    raise BusinessRuleError(
                        "This user still has active loans or reservations. Return books and cancel reservations first."
                    )
                if row["IsAdmin"] and self._admin_count(conn) <= 1:
                    raise BusinessRuleError("Cannot delete the last administrator account.")
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("delete_user", str(exc))
            return False, "Deletion failed because of a database error."
        log_operation("DELETE_USER", sid, "user account deleted")
        return True, f"User {sid} has been deleted."


user_service = UserService()
