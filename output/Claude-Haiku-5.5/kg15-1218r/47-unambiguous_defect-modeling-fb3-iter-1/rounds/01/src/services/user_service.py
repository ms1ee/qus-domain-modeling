"""User account management: registration, authentication, CRUD and roles."""
import hmac
import sqlite3

from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD
from models.entities import User
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


class UserService:
    def get_user_by_id(self, student_id):
        key = (student_id or "").strip()
        if not key:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (key,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(r) for r in rows]

    def authenticate(self, student_id, password):
        """Return the user when the password matches its MD5 hash, otherwise None."""
        if not password:
            return None
        user = self.get_user_by_id(student_id)
        if user is None:
            return None
        if hmac.compare_digest(user.password_hash, encryptor.md5_hash(password)):
            return user
        return None

    def register_user(self, student_id, name, password, tel=None):
        sid = (student_id or "").strip()
        uname = (name or "").strip()
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_name(uname)
        if not ok:
            return False, err
        ok, err = validator.validate_password(password)
        if not ok:
            return False, err
        ok, err = validator.validate_tel(tel)
        if not ok:
            return False, err
        tel_value = (tel or "").strip() or None
        try:
            with db_manager.transaction() as cur:
                if cur.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone():
                    return False, "This student ID is already registered."
                cur.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, uname, encryptor.md5_hash(password), tel_value),
                )
        except sqlite3.Error as exc:
            log_error("REGISTER", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("REGISTER", sid, "new regular user registered")
        return True, f"Registration successful! Welcome, {uname}. Your student ID is {sid}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        updates = {}
        if name is not None and name.strip():
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            updates["Name"] = name.strip()
        if password is not None and password != "":
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            updates["Password"] = encryptor.md5_hash(password)
        if tel is not None and tel.strip():
            ok, err = validator.validate_tel(tel)
            if not ok:
                return False, err
            updates["tel"] = tel.strip()
        if not updates:
            return False, "No changes were provided."
        assignments = ", ".join(f"{col} = ?" for col in updates)
        params = list(updates.values()) + [user.student_id]
        if not db_manager.execute_update(f"UPDATE user SET {assignments} WHERE StudentId = ?", params):
            return False, DB_ERROR_MESSAGE
        log_operation("UPDATE_USER", user.student_id, f"updated fields: {', '.join(updates)}")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges. Returns (success, message)."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if user.is_admin == target:
            return True, f"No change: user already has the role {user.role_name}."
        try:
            with db_manager.transaction() as cur:
                if target == 0:
                    admins = cur.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
                    if admins <= 1:
                        return False, "Cannot demote the last administrator."
                cur.execute("UPDATE user SET IsAdmin = ? WHERE StudentId = ?", (target, user.student_id))
        except sqlite3.Error as exc:
            log_error("SET_ROLE", str(exc))
            return False, DB_ERROR_MESSAGE
        new_role = "Administrator" if target else "Regular User"
        log_operation("SET_ROLE", user.student_id, f"role changed to {new_role}")
        return True, f"User {user.student_id} is now a {new_role}."

    def delete_user(self, student_id):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as cur:
                active = cur.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (user.student_id,),
                ).fetchone()["c"]
                if active:
                    return False, "This user has active loans or reservations. Resolve them before deleting."
                if user.is_administrator:
                    admins = cur.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
                    if admins <= 1:
                        return False, "Cannot delete the last administrator."
                cur.execute("DELETE FROM user_book WHERE StudentId = ?", (user.student_id,))
                cur.execute("DELETE FROM user WHERE StudentId = ?", (user.student_id,))
        except sqlite3.Error as exc:
            log_error("DELETE_USER", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("DELETE_USER", user.student_id, "user account deleted")
        return True, f"User {user.student_id} has been deleted."

    def ensure_default_admin(self):
        """Make sure at least one administrator exists. Returns True when one was created or promoted."""
        try:
            with db_manager.transaction() as cur:
                admins = cur.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
                if admins > 0:
                    return False
                existing = cur.execute("SELECT 1 FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,)).fetchone()
                if existing:
                    cur.execute("UPDATE user SET IsAdmin = 1 WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
                else:
                    cur.execute(
                        "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                        (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                    )
        except sqlite3.Error as exc:
            log_error("DEFAULT_ADMIN", str(exc))
            return False
        log_operation("INIT_ADMIN", DEFAULT_ADMIN_ID, "default administrator ensured")
        return True


user_service = UserService()
