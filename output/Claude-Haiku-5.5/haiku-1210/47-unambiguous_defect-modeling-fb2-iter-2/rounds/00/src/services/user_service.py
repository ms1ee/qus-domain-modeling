"""User management: registration, lookup, update, privilege changes and deletion."""
import sqlite3

from services.auth_service import auth_service
from services.borrow_service import remove_reservation_in_transaction
from services.errors import BusinessError
from utils.database import db_manager, fetch_all, fetch_one, run
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


def _text(value):
    return "" if value is None else str(value).strip()


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        sid = _text(student_id)
        user_name = _text(name)
        contact = _text(tel)

        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        ok, error = validator.validate_name(user_name)
        if not ok:
            return False, error
        ok, error = validator.validate_password(password)
        if not ok:
            return False, error
        ok, error = validator.validate_tel(contact)
        if not ok:
            return False, error

        try:
            with db_manager.transaction() as conn:
                run(
                    conn,
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, user_name, encryptor.md5_hash(password), contact or None),
                )
        except sqlite3.IntegrityError:
            return False, f"Student ID '{sid}' is already registered."
        except sqlite3.Error as exc:
            log_error("register_user", str(exc))
            return False, "Registration failed due to a database error."

        log_operation("REGISTER", auth_service.operator_id(), f"new user={sid}")
        return True, f"Registration successful! Welcome, {user_name}. Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        rows = db_manager.execute_query(
            "SELECT * FROM user WHERE StudentId = ?", (_text(student_id),)
        )
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
        )

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update user fields. None keeps a value; empty tel clears it. Returns (bool, str)."""
        sid = _text(student_id)
        current = self.get_user_by_id(sid)
        if current is None:
            return False, f"User '{sid}' was not found."

        new_name = current["Name"]
        new_tel = current["tel"]
        new_password = current["Password"]
        if name is not None:
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            new_name = _text(name)
        if tel is not None:
            ok, error = validator.validate_tel(tel)
            if not ok:
                return False, error
            new_tel = _text(tel) or None
        if password is not None:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            new_password = encryptor.md5_hash(password)

        try:
            with db_manager.transaction() as conn:
                run(
                    conn,
                    "UPDATE user SET Name = ?, tel = ?, Password = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (new_name, new_tel, new_password, sid),
                )
        except sqlite3.Error as exc:
            log_error("update_user", str(exc))
            return False, "Update failed due to a database error."

        log_operation("USER_UPDATE", auth_service.operator_id(), f"updated user={sid}")
        return True, f"User '{sid}' updated successfully."

    def _admin_count(self, conn):
        return int(fetch_one(conn, "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")["c"])

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator privilege. Returns (bool, str)."""
        sid = _text(student_id)
        target = 1 if is_admin else 0
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError(f"User '{sid}' was not found.")
                if target == 0 and int(user["IsAdmin"] or 0) == 1 and self._admin_count(conn) <= 1:
                    raise BusinessError("At least one administrator must remain in the system.")
                run(
                    conn,
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (target, sid),
                )
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("set_user_role", str(exc))
            return False, "Privilege change failed due to a database error."

        role = "administrator" if target else "regular user"
        log_operation("ROLE_CHANGE", auth_service.operator_id(), f"user={sid} role={role}")
        return True, f"User '{sid}' is now a {role}."

    def delete_user(self, student_id):
        """Delete a user. Users with active loans cannot be deleted. Returns (bool, str)."""
        sid = _text(student_id)
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError(f"User '{sid}' was not found.")
                loans = int(
                    fetch_one(
                        conn,
                        "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                        (sid,),
                    )["c"]
                )
                if loans > 0:
                    raise BusinessError(
                        f"Cannot delete: the user still has {loans} book(s) on loan. Return them first."
                    )
                if int(user["IsAdmin"] or 0) == 1 and self._admin_count(conn) <= 1:
                    raise BusinessError("Cannot delete the last administrator.")
                reservations = fetch_all(
                    conn,
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0",
                    (sid,),
                )
                for item in reservations:
                    remove_reservation_in_transaction(conn, sid, item["BookId"])
                run(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("delete_user", str(exc))
            return False, "Deletion failed due to a database error."

        log_operation("USER_DELETE", auth_service.operator_id(), f"deleted user={sid}")
        return True, f"User '{sid}' has been deleted."


user_service = UserService()
