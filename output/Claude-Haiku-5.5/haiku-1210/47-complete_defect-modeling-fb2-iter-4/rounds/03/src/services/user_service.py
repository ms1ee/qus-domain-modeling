"""User account service: registration, lookup, maintenance, and permissions."""
import sqlite3

from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD
from utils.database import (ACTIVE_LOAN_CONDITION, ACTIVE_RESERVATION_CONDITION,
                            BusinessRuleError, db_manager, fetch_one)
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    """Manages user accounts. Callers (menus) are responsible for permission checks."""

    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")

    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS value FROM user")
        return rows[0]["value"] if rows else 0

    def register_user(self, student_id, name, password, tel=None):
        """Register a new regular user. Returns (success, message)."""
        sid = _clean(student_id)
        user_name = _clean(name)
        for ok, msg in (validator.validate_student_id(sid),
                        validator.validate_name(user_name),
                        validator.validate_password(password),
                        validator.validate_tel(tel)):
            if not ok:
                return False, msg
        contact = _clean(tel) or None
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID {sid} is already registered."
        rowcount = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (sid, user_name, encryptor.md5_hash(password), contact),
        )
        if rowcount != 1:
            return False, "Registration failed due to a database error. Please try again later."
        log_operation("REGISTER", sid, f"name={user_name}")
        return True, f"Registration successful! Welcome, {user_name}. Your student ID is {sid}."

    def ensure_default_admin(self):
        """Create the default administrator if no administrator exists. Returns True if created."""
        rows = db_manager.execute_query("SELECT COUNT(*) AS value FROM user WHERE IsAdmin = 1")
        if rows and rows[0]["value"] > 0:
            return False
        if self.get_user_by_id(DEFAULT_ADMIN_ID) is not None:
            return self.set_admin(DEFAULT_ADMIN_ID, True)[0]
        rowcount = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin) VALUES (?, ?, ?, 1)",
            (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
        )
        if rowcount == 1:
            log_operation("BOOTSTRAP_ADMIN", DEFAULT_ADMIN_ID, "default administrator created")
            return True
        return False

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update a user. None keeps a field; for tel, an empty string clears it."""
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, f"User {sid} not found."
        new_name = user["Name"]
        if name is not None and _clean(name):
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            new_name = _clean(name)
        new_password = user["Password"]
        if password is not None and str(password) != "":
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            new_password = encryptor.md5_hash(password)
        new_tel = user["tel"]
        if tel is not None:
            text = _clean(tel)
            ok, msg = validator.validate_tel(text)
            if not ok:
                return False, msg
            new_tel = text or None
        rowcount = db_manager.execute_update(
            "UPDATE user SET Name = ?, Password = ?, tel = ?, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE StudentId = ?",
            (new_name, new_password, new_tel, sid),
        )
        if rowcount != 1:
            return False, "Update failed due to a database error."
        log_operation("UPDATE_USER", sid, "profile updated")
        return True, f"User {sid} updated successfully."

    def delete_user(self, student_id, acting_student_id=None):
        """Delete a user and their history. Blocked if the user has active loans or reservations."""
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, f"User {sid} not found."
        if acting_student_id is not None and acting_student_id == sid:
            return False, "You cannot delete the account you are logged in with."
        rows = db_manager.execute_query(
            f"SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
            f"AND ({ACTIVE_LOAN_CONDITION} OR {ACTIVE_RESERVATION_CONDITION})",
            (sid,),
        )
        if rows and rows[0]["cnt"] > 0:
            return False, ("User has active loans or reservations. Ask the user to return books "
                           "or cancel reservations first.")
        try:
            with db_manager.transaction() as conn:
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except sqlite3.Error:
            return False, "Deletion failed due to a database error."
        log_operation("DELETE_USER", acting_student_id, f"deleted user {sid}")
        return True, f"User {sid} deleted."

    def set_admin(self, student_id, is_admin, acting_student_id=None):
        """Grant or revoke administrator privilege. Returns (success, message)."""
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, f"User {sid} not found."
        if acting_student_id == sid and not is_admin:
            return False, "You cannot remove your own administrator privilege."
        rowcount = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (1 if is_admin else 0, sid),
        )
        if rowcount != 1:
            return False, "Permission update failed due to a database error."
        log_operation("SET_PERMISSION", acting_student_id, f"{sid} admin={bool(is_admin)}")
        role = "an administrator" if is_admin else "a regular user"
        return True, f"{sid} is now {role}."


user_service = UserService()
