"""User account management: registration, CRUD and privilege control."""
import re
import sqlite3

from utils.database import BusinessRuleError, DatabaseError, DB_ERROR_MESSAGE, db_manager, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

_MD5_RE = re.compile(r"[0-9a-fA-F]{32}")


class UserService:
    """Operations on the user table. Permission checks are performed by the menus."""

    def _admin_count(self, conn):
        return fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")["cnt"]

    def add_user(self, student_id, name, password, tel=None, is_admin=False,
                 password_is_hash=False, operator="system"):
        """Create an account. Passwords are stored as MD5 hashes."""
        sid = str(student_id or "").strip()
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        display_name = str(name or "").strip()
        ok, err = validator.validate_name(display_name)
        if not ok:
            return False, err
        if password_is_hash:
            if not _MD5_RE.fullmatch(str(password or "")):
                return False, "Password hash must be a 32-character hexadecimal MD5 value."
            pwd_hash = str(password).lower()
        else:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            pwd_hash = encryptor.md5_hash(password)
        contact = str(tel or "").strip() or None
        if contact is not None:
            ok, err = validator.validate_contact(contact)
            if not ok:
                return False, err
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT 1 AS found FROM user WHERE StudentId = ?", (sid,)) is not None:
                    raise BusinessRuleError(f"Student ID '{sid}' is already registered.")
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    (sid, display_name, pwd_hash, 1 if is_admin else 0, contact),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("add_user", str(exc))
            return False, DB_ERROR_MESSAGE
        role = "administrator" if is_admin else "regular user"
        log_operation("add_user", operator, f"created {role} account {sid}")
        return True, f"Registration successful! Account '{sid}' ({display_name}) was created as a {role}."

    def register_user(self, student_id, name, password, tel=None):
        """Self-service registration: 4 items (student ID, name, password, contact)."""
        return self.add_user(student_id, name, password, tel, is_admin=False,
                             operator="self-registration")

    def get_user_by_id(self, student_id):
        sid = str(student_id or "").strip()
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        if not rows:
            return None
        return {key: value for key, value in rows[0].items() if key != "Password"}

    def get_all_users(self):
        return db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId")

    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")
        return int(rows[0]["cnt"]) if rows else 0

    def update_user(self, student_id, name=None, tel=None, password=None, operator="system"):
        """Update selected fields. None means unchanged; an empty tel clears the contact."""
        sid = str(student_id or "").strip()
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        updates = {}
        if name is not None:
            new_name = str(name).strip()
            ok, err = validator.validate_name(new_name)
            if not ok:
                return False, err
            updates["Name"] = new_name
        if tel is not None:
            contact = str(tel).strip()
            if contact:
                ok, err = validator.validate_contact(contact)
                if not ok:
                    return False, err
            updates["tel"] = contact or None
        if password is not None:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            updates["Password"] = encryptor.md5_hash(password)
        if not updates:
            return False, "No changes were specified."
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT 1 AS found FROM user WHERE StudentId = ?", (sid,)) is None:
                    raise BusinessRuleError(f"User '{sid}' was not found.")
                columns = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(f"UPDATE user SET {columns}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                             (*updates.values(), sid))
        except BusinessRuleError as exc:
            return False, str(exc)
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("update_user", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("update_user", operator, f"updated fields {', '.join(updates)} of {sid}")
        return True, f"User '{sid}' updated successfully."

    def set_admin_flag(self, student_id, is_admin, operator="system"):
        """Grant or revoke administrator privilege."""
        sid = str(student_id or "").strip()
        if sid == operator and not is_admin:
            return False, "You cannot remove your own administrator privilege."
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessRuleError(f"User '{sid}' was not found.")
                if not is_admin and user["IsAdmin"] == 1 and self._admin_count(conn) <= 1:
                    raise BusinessRuleError("At least one administrator must remain in the system.")
                conn.execute("UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                             (1 if is_admin else 0, sid))
        except BusinessRuleError as exc:
            return False, str(exc)
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("set_admin_flag", str(exc))
            return False, DB_ERROR_MESSAGE
        role = "administrator" if is_admin else "regular user"
        log_operation("set_privilege", operator, f"{sid} is now a {role}")
        return True, f"User '{sid}' is now a {role}."

    def delete_user(self, student_id, operator="system"):
        """Delete an account. Refused while the user has active loans or reservations."""
        sid = str(student_id or "").strip()
        if sid == operator:
            return False, "You cannot delete the account you are currently using."
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessRuleError(f"User '{sid}' was not found.")
                active = fetch_one(conn,
                                   "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                                   "AND (BorrowState = 1 OR BookingState > 0)", (sid,))["cnt"]
                if active:
                    raise BusinessRuleError("This user has active loans or reservations and cannot be deleted.")
                if user["IsAdmin"] == 1 and self._admin_count(conn) <= 1:
                    raise BusinessRuleError("The last administrator account cannot be deleted.")
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("delete_user", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("delete_user", operator, f"deleted account {sid}")
        return True, f"User '{sid}' has been deleted."


user_service = UserService()
