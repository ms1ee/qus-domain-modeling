"""User account management: registration, queries, updates, roles and deletion."""
import sqlite3

from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD
from services.circulation_helpers import remove_reservation
from services.errors import SYSTEM_ERROR, BusinessError
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class UserService:
    @staticmethod
    def _norm(student_id):
        return (student_id or "").strip()

    def get_user_by_id(self, student_id):
        """Return the user row (dict, including the password hash) or None."""
        rows = db_manager.execute_query(
            "SELECT * FROM user WHERE StudentId = ?", (self._norm(student_id),)
        )
        return rows[0] if rows else None

    def get_all_users(self):
        """Return all users without password hashes."""
        return db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
        )

    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")
        return rows[0]["c"] if rows else 0

    def _admin_count(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return rows[0]["c"] if rows else 0

    def _create_user(self, student_id, name, password, tel, is_admin):
        sid = self._norm(student_id)
        name = (name or "").strip()
        tel = (tel or "").strip()
        valid, message = validator.validate_student_id(sid)
        if not valid:
            return False, message
        valid, message = validator.validate_name(name)
        if not valid:
            return False, message
        valid, message = validator.validate_password(password)
        if not valid:
            return False, message
        if tel:
            valid, message = validator.validate_tel(tel)
            if not valid:
                return False, message
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, name, encryptor.md5_hash(password), 1 if is_admin else 0, tel or None),
            )
        except sqlite3.IntegrityError:
            return False, f"Student ID '{sid}' is already registered."
        except sqlite3.Error:
            return False, SYSTEM_ERROR
        log_operation("register_user", sid, "role=admin" if is_admin else "role=user")
        return True, f"Registration successful! Welcome, {name}. Your student ID is {sid}."

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        return self._create_user(student_id, name, password, tel, is_admin=0)

    def ensure_default_admin(self):
        """Create the default administrator when no administrator exists. Returns True if created."""
        if self._admin_count() > 0:
            return False
        existing = self.get_user_by_id(DEFAULT_ADMIN_ID)
        if existing is not None:
            try:
                db_manager.execute_update("UPDATE user SET IsAdmin = 1 WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
                return True
            except sqlite3.Error:
                return False
        ok, _ = self._create_user(DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD, None, 1)
        return ok

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. Returns (success, message)."""
        sid = self._norm(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        sets, params = [], []
        if name is not None:
            valid, message = validator.validate_name(name)
            if not valid:
                return False, message
            sets.append("Name = ?")
            params.append(name.strip())
        if password is not None:
            valid, message = validator.validate_password(password)
            if not valid:
                return False, message
            sets.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            if tel.strip() == "":
                sets.append("tel = ?")
                params.append(None)
            else:
                valid, message = validator.validate_tel(tel)
                if not valid:
                    return False, message
                sets.append("tel = ?")
                params.append(tel.strip())
        if not sets:
            return False, "No changes were provided."
        sets.append("UpdateTime = CURRENT_TIMESTAMP")
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(sets)} WHERE StudentId = ?", params + [sid]
            )
        except sqlite3.Error:
            return False, SYSTEM_ERROR
        log_operation("update_user", sid, "profile updated")
        return True, f"User '{sid}' updated successfully."

    def set_user_role(self, student_id, is_admin, acting_id=None):
        """Grant or revoke administrator rights. Returns (success, message)."""
        sid = self._norm(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if not is_admin:
            if sid == acting_id:
                return False, "You cannot remove your own administrator rights."
            if int(user["IsAdmin"] or 0) == 1 and self._admin_count() <= 1:
                return False, "At least one administrator must remain in the system."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except sqlite3.Error:
            return False, SYSTEM_ERROR
        log_operation("set_role", acting_id or "system", f"{sid} admin={int(bool(is_admin))}")
        role = "an administrator" if is_admin else "a regular user"
        return True, f"User '{sid}' is now {role}."

    def delete_user(self, student_id, acting_id=None):
        """Delete a user. Refused while the user has active loans or is in the queue."""
        sid = self._norm(student_id)
        if sid == acting_id:
            return False, "You cannot delete the account you are logged in with."
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if int(user["IsAdmin"] or 0) == 1 and self._admin_count() <= 1:
            return False, "The last administrator cannot be deleted."
        try:
            with db_manager.transaction() as tx:
                active = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )[0]["c"]
                if active:
                    raise BusinessError("This user still has books on loan. The books must be returned first.")
                reservations = tx.query(
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BorrowState = 0 "
                    "AND ReturnTime IS NULL AND BookingState > 0",
                    (sid,),
                )
                for row in reservations:
                    remove_reservation(tx, sid, row["BookId"])
                tx.update("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                tx.update("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error:
            return False, SYSTEM_ERROR
        log_operation("delete_user", acting_id or "system", sid)
        return True, f"User '{sid}' has been deleted."


user_service = UserService()
