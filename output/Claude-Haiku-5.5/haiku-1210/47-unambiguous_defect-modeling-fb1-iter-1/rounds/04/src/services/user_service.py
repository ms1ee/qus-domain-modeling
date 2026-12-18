"""User account management: registration, queries, updates, roles and deletion."""
import sqlite3

from services.auth_service import auth_service
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator


class UserService:
    def get_user_by_id(self, student_id):
        sid = clean_text(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")

    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")
        return rows[0]["cnt"] if rows else 0

    def register_user(self, student_id, name, password, tel=None, is_admin=False):
        sid = clean_text(student_id)
        name = clean_text(name)
        tel = clean_text(tel) or None
        for ok, msg in (
            validator.validate_student_id(sid),
            validator.validate_name(name),
            validator.validate_password(password),
        ):
            if not ok:
                return False, msg
        if tel:
            ok, msg = validator.validate_contact(tel)
            if not ok:
                return False, msg
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."
        result = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
            (sid, name, encryptor.md5_hash(password), 1 if is_admin else 0, tel),
        )
        if result is None:
            return False, "Registration failed due to a database error."
        log_operation("register_user", sid, "new account registered")
        return True, f"Registration successful! Student ID: {sid}, Name: {name}."

    def update_user(self, student_id, name=None, tel=None, password=None):
        sid = clean_text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            name = clean_text(name)
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(name)
        if tel is not None:
            tel = clean_text(tel)
            if tel:
                ok, msg = validator.validate_contact(tel)
                if not ok:
                    return False, msg
            assignments.append("tel = ?")
            params.append(tel or None)
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        result = db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
        )
        if result is None:
            return False, "Update failed due to a database error."
        auth_service.refresh_current_user()
        log_operation("update_user", sid, "user information updated")
        return True, f"User '{sid}' updated successfully."

    def set_admin_role(self, student_id, is_admin):
        sid = clean_text(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        current = auth_service.current_user
        if current and current["StudentId"] == sid and not is_admin:
            return False, "You cannot remove your own administrator rights."
        target = 1 if is_admin else 0
        if int(user.get("IsAdmin") or 0) == target:
            return True, "No change: the user already has that role."
        result = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (target, sid),
        )
        if result is None:
            return False, "Role change failed due to a database error."
        auth_service.refresh_current_user()
        log_operation("set_role", current["StudentId"] if current else "system",
                      f"user {sid} administrator={bool(target)}")
        return True, f"User '{sid}' is now {'an administrator' if is_admin else 'a regular user'}."

    def delete_user(self, student_id):
        sid = clean_text(student_id)
        current = auth_service.current_user
        if current and current["StudentId"] == sid:
            return False, "You cannot delete the account you are logged in with."

        def _tx(cursor):
            cursor.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
            if cursor.fetchone() is None:
                raise LookupError("User not found.")
            cursor.execute(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                "AND (BorrowState = 1 OR BookingState > 0)",
                (sid,),
            )
            if cursor.fetchone()["cnt"] > 0:
                raise ValueError("The user still has active loans or reservations. Resolve them first.")
            cursor.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
            cursor.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
            return True

        try:
            db_manager.run_in_transaction(_tx)
        except (LookupError, ValueError) as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("delete_user", str(exc))
            return False, "Deletion failed due to a database error."
        log_operation("delete_user", current["StudentId"] if current else "system", f"user {sid} deleted")
        return True, f"User '{sid}' has been deleted."


user_service = UserService()
