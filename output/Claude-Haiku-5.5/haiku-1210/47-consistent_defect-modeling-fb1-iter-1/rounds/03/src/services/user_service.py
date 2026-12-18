"""User account management: registration, lookup, update, deletion and roles."""
import re
import sqlite3

from utils.database import DB_ERROR_MESSAGE, db_manager, fetch_one, fetch_scalar, safe_db
from utils.encrypt import encryptor
from utils.logger import current_actor, log_operation
from utils.validators import validator

_HASH_RE = re.compile(r"[0-9a-f]{32}")


def _clean_tel(tel):
    if tel is None:
        return None
    text = str(tel).strip()
    return text or None


class UserService:
    @safe_db(lambda: None)
    def get_user_by_id(self, student_id):
        sid = str(student_id or "").strip()
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    @safe_db(lambda: [])
    def get_all_users(self):
        return db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId")

    @safe_db(lambda: 0)
    def count_users(self):
        return db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"]

    @safe_db(lambda: (False, DB_ERROR_MESSAGE))
    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        for ok, err in (validator.validate_student_id(student_id),
                        validator.validate_name(name),
                        validator.validate_password(password),
                        validator.validate_tel(tel)):
            if not ok:
                return False, err
        sid = str(student_id).strip()
        return self._create(sid, str(name).strip(), encryptor.md5_hash(password),
                            _clean_tel(tel), 0, "REGISTER", sid)

    def _create(self, sid, name, password_hash, tel, is_admin, operation, actor):
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, f"Student ID {sid} is already registered."
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    (sid, name, password_hash, is_admin, tel),
                )
        except sqlite3.IntegrityError:
            return False, f"Student ID {sid} is already registered."
        log_operation(operation, actor, f"Created user {sid} ({name}), admin={is_admin}")
        return True, f"Registration successful! Student ID: {sid}, Name: {name}."

    @safe_db(lambda: (False, DB_ERROR_MESSAGE))
    def import_user(self, student_id, name, password, tel=None, is_admin=0):
        """Create a user from imported data. A 32-character hex password is treated as an existing MD5 hash."""
        for ok, err in (validator.validate_student_id(student_id), validator.validate_name(name),
                        validator.validate_tel(tel)):
            if not ok:
                return False, err
        pwd = "" if password is None else str(password)
        if _HASH_RE.fullmatch(pwd):
            hashed = pwd
        else:
            ok, err = validator.validate_password(pwd)
            if not ok:
                return False, err
            hashed = encryptor.md5_hash(pwd)
        sid = str(student_id).strip()
        return self._create(sid, str(name).strip(), hashed, _clean_tel(tel),
                            1 if int(is_admin or 0) == 1 else 0, "IMPORT_USER", None)

    @safe_db(lambda: (False, DB_ERROR_MESSAGE))
    def update_user(self, student_id, name=None, tel=None, password=None):
        sid = str(student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params, changed = [], [], []
        if name is not None:
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            assignments.append("Name = ?")
            params.append(str(name).strip())
            changed.append("name")
        if tel is not None:
            ok, err = validator.validate_tel(tel)
            if not ok:
                return False, err
            assignments.append("tel = ?")
            params.append(_clean_tel(tel))
            changed.append("contact")
        if password is not None and str(password) != "":
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if not assignments:
            return False, "No changes were entered."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        with db_manager.transaction() as conn:
            conn.execute(f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                         (*params, sid))
        log_operation("UPDATE_USER", None, f"Updated user {sid}: {', '.join(changed)}")
        return True, "User information updated successfully."

    @safe_db(lambda: (False, DB_ERROR_MESSAGE))
    def delete_user(self, student_id):
        sid = str(student_id or "").strip()
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if sid == current_actor():
            return False, "You cannot delete the account you are currently logged in with."
        with db_manager.transaction() as conn:
            if int(user["IsAdmin"] or 0) == 1 and fetch_scalar(
                    conn, "SELECT COUNT(*) FROM user WHERE IsAdmin = 1") <= 1:
                return False, "Cannot delete the only administrator."
            active = fetch_scalar(
                conn,
                "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                (sid,))
            if active:
                return False, "This user still has active loans or reservations. Process them first."
            conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
            conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        log_operation("DELETE_USER", None, f"Deleted user {sid}")
        return True, f"User {sid} deleted successfully."

    @safe_db(lambda: (False, DB_ERROR_MESSAGE))
    def set_user_role(self, student_id, is_admin):
        sid = str(student_id or "").strip()
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        with db_manager.transaction() as conn:
            if target == 0 and int(user["IsAdmin"] or 0) == 1 and fetch_scalar(
                    conn, "SELECT COUNT(*) FROM user WHERE IsAdmin = 1") <= 1:
                return False, "At least one administrator must remain in the system."
            conn.execute("UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                         (target, sid))
        log_operation("SET_ROLE", None, f"User {sid} role set to {'administrator' if target else 'regular user'}")
        return True, f"{sid} is now {'an administrator' if target else 'a regular user'}."


user_service = UserService()
