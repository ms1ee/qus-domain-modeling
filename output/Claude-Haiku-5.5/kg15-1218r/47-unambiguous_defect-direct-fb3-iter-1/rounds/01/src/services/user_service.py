"""User account management (registration, query, update, permissions, deletion)."""

import sqlite3

from services.auth_service import auth_service
from utils.database import DatabaseError, cancel_reservation_tx, db_manager, scalar_tx
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


def _public(row):
    """Remove sensitive fields from a user row."""
    return {key: value for key, value in row.items() if key != "Password"}


class UserService:
    """CRUD operations and permission management for user accounts."""

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        for ok, msg in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_contact(tel),
        ):
            if not ok:
                return False, msg
        sid = str(student_id).strip()
        if self.get_user_by_id(sid) is not None:
            return False, "This student ID is already registered."
        clean_name = str(name).strip()
        contact = str(tel).strip() if tel and str(tel).strip() else None
        inserted = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (sid, clean_name, encryptor.md5_hash(password), contact),
        )
        if not inserted:
            return False, "Registration failed due to a database error. Please try again."
        log_operation("register", sid, "new regular user")
        return True, f"Registration successful! Welcome, {clean_name}. Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        """Return the user (without password hash) or None."""
        sid = str(student_id or "").strip()
        if not sid:
            return None
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime "
            "FROM user WHERE StudentId = ?",
            (sid,),
        )
        return _public(rows[0]) if rows else None

    def get_all_users(self):
        """Return all users ordered by student ID (without password hashes)."""
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime "
            "FROM user ORDER BY StudentId"
        )
        return [_public(row) for row in rows]

    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")
        return int(rows[0]["c"]) if rows else 0

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update selected user fields. None means keep the current value."""
        sid = str(student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if tel is not None:
            ok, msg = validator.validate_contact(tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(str(tel).strip() or None)
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were provided."
        sql = f"UPDATE user SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?"
        if not db_manager.execute_update(sql, tuple(params) + (sid,)):
            return False, "Update failed due to a database error."
        log_operation("user_update", auth_user(), f"updated user {sid}")
        return True, f"User {sid} updated successfully."

    def set_permission(self, student_id, is_admin, operator_id=None):
        """Grant or revoke administrator rights."""
        sid = str(student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        if operator_id == sid and not is_admin:
            return False, "You cannot remove your own administrator rights."
        flag = 1 if is_admin else 0
        if not db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (flag, sid),
        ):
            return False, "Permission change failed due to a database error."
        role = "administrator" if is_admin else "regular user"
        log_operation("permission_change", operator_id or "system", f"{sid} -> {role}")
        return True, f"User {sid} is now a {role}."

    def delete_user(self, student_id, operator_id=None):
        """Delete a user after ensuring no books are on loan."""
        sid = str(student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        if operator_id == sid:
            return False, "You cannot delete your own account."
        try:
            with db_manager.transaction() as conn:
                active = scalar_tx(
                    conn,
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )
                if active:
                    raise ValueError("This user still has borrowed books. Their books must be returned first.")
                reserved = conn.execute(
                    "SELECT BookId, BookingState FROM user_book WHERE StudentId = ? AND BookingState > 0",
                    (sid,),
                ).fetchall()
                for row in reserved:
                    cancel_reservation_tx(conn, sid, row["BookId"], row["BookingState"])
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except ValueError as exc:
            return False, str(exc)
        except (DatabaseError, sqlite3.Error) as exc:
            log_error("delete_user", str(exc))
            return False, "Deletion failed due to a database error."
        log_operation("user_delete", operator_id or "system", f"deleted user {sid}")
        return True, f"User {sid} has been deleted."


def auth_user():
    """Return the currently logged-in student ID for audit logs."""
    return auth_service.current_student_id() or "system"


user_service = UserService()
