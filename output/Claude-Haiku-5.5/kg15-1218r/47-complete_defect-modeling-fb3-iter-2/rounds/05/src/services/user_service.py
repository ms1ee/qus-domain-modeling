"""User account service: registration, lookup, profile updates, roles and deletion."""
import sqlite3

from utils.database import TransactionAborted, db_manager, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


def _norm_id(value):
    return "" if value is None else str(value).strip()


class UserService:
    """CRUD operations on user accounts. Permission checks are done by the menus."""

    def get_user_by_id(self, student_id):
        sid = _norm_id(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
        )

    def register_user(self, student_id, name, password, tel=None):
        for ok, msg in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ):
            if not ok:
                return False, msg

        sid = _norm_id(student_id)
        clean_name = str(name).strip()
        clean_tel = _norm_id(tel) or None

        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."

        rows = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (sid, clean_name, encryptor.md5_hash(password), clean_tel),
        )
        if rows <= 0:
            return False, "Registration failed because of a database error."
        log_operation("REGISTER", sid, "account created")
        return True, f"Registration successful! Welcome, {clean_name}. Your student ID is {sid}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update profile fields. None means unchanged; an empty tel clears the contact."""
        sid = _norm_id(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."

        sets, params = [], []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            sets.append("Name = ?")
            params.append(str(name).strip())
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            sets.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            if _norm_id(tel) == "":
                sets.append("tel = NULL")
            else:
                ok, msg = validator.validate_tel(tel)
                if not ok:
                    return False, msg
                sets.append("tel = ?")
                params.append(str(tel).strip())

        if not sets:
            return False, "No changes were specified."
        sets.append("UpdateTime = CURRENT_TIMESTAMP")
        rows = db_manager.execute_update(
            f"UPDATE user SET {', '.join(sets)} WHERE StudentId = ?",
            tuple(params) + (sid,),
        )
        if rows <= 0:
            return False, "Update failed because of a database error."
        log_operation("UPDATE_USER", sid, "profile updated")
        return True, "User information updated successfully."

    def set_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges."""
        sid = _norm_id(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        value = 1 if is_admin else 0
        rows = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (value, sid),
        )
        if rows <= 0:
            return False, "Permission change failed because of a database error."
        role = "administrator" if value else "regular user"
        log_operation("SET_ROLE", sid, f"role set to {role}")
        return True, f"User '{sid}' is now a {role}."

    def delete_user(self, student_id):
        """Delete a user. Refused while the user has active loans or reservations."""
        sid = _norm_id(student_id)
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT Name FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise TransactionAborted("User not found.")
                active = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )["c"]
                if active:
                    raise TransactionAborted("This user still has borrowed books or reservations and cannot be deleted.")
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except TransactionAborted as exc:
            return False, str(exc)
        except (sqlite3.Error, OSError) as exc:
            log_error("DELETE_USER", f"{sid}: {exc}")
            return False, "A database error occurred. The user was not deleted."
        log_operation("DELETE_USER", sid, "user deleted")
        return True, f"User '{sid}' has been deleted."


user_service = UserService()
