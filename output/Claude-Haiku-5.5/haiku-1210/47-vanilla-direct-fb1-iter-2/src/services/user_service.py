"""User account management service."""
import datetime
import hmac
import sqlite3

from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD
from utils.database import db_manager, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator


def _now() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _sanitize(row):
    """Return a copy of a user row without the password hash."""
    if row is None:
        return None
    data = dict(row)
    data.pop("Password", None)
    return data


class UserService:
    """CRUD operations and authentication checks for user accounts."""

    def register_user(self, student_id, name, password, tel=None):
        student_id = _clean(student_id) or ""
        name = _clean(name) or ""
        tel = _clean(tel)
        checks = (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_contact(tel),
        )
        for ok, msg in checks:
            if not ok:
                return False, msg
        now = _now()
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)):
                    return False, "This student ID is already registered."
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime) "
                    "VALUES (?, ?, ?, 0, ?, ?, ?)",
                    (student_id, name, encryptor.md5_hash(password), tel, now, now),
                )
        except sqlite3.IntegrityError:
            return False, "This student ID is already registered."
        except sqlite3.Error as exc:
            log_error("register_user", str(exc))
            return False, "A database error occurred. Registration was not completed."
        log_operation("register_user", student_id, "new account registered")
        return True, f"Registration successful! Welcome, {name}. Your student ID is {student_id}."

    def get_user_by_id(self, student_id):
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        return _sanitize(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [_sanitize(row) for row in rows]

    def count_users(self) -> int:
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")
        return int(rows[0]["cnt"]) if rows else 0

    def verify_credentials(self, student_id, password):
        """Return the sanitized user if the credentials match, otherwise None."""
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        if not rows:
            return None
        expected = rows[0]["Password"] or ""
        if hmac.compare_digest(expected, encryptor.md5_hash(password)):
            return _sanitize(rows[0])
        return None

    def update_user(self, student_id, name=None, password=None, tel=None):
        student_id = _clean(student_id) or ""
        updates = {}
        checks = []
        if name is not None:
            checks.append(validator.validate_name(name))
            updates["Name"] = _clean(name)
        if password is not None:
            checks.append(validator.validate_password(password))
            updates["Password"] = encryptor.md5_hash(password)
        if tel is not None:
            checks.append(validator.validate_contact(tel))
            updates["tel"] = _clean(tel)
        for ok, msg in checks:
            if not ok:
                return False, msg
        if not updates:
            return False, "No changes were specified."
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)) is None:
                    return False, "User not found."
                updates["UpdateTime"] = _now()
                assignments = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(f"UPDATE user SET {assignments} WHERE StudentId = ?",
                             (*updates.values(), student_id))
        except sqlite3.Error as exc:
            log_error("update_user", str(exc))
            return False, "A database error occurred. The update was not saved."
        log_operation("update_user", student_id, f"fields updated: {', '.join(k for k in updates if k != 'UpdateTime')}")
        return True, "User information updated and confirmed in the database."

    def set_user_role(self, student_id, is_admin: bool):
        student_id = _clean(student_id) or ""
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if user is None:
                    return False, "User not found."
                if not is_admin and int(user["IsAdmin"] or 0) == 1:
                    admins = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
                    if admins and int(admins["cnt"]) <= 1:
                        return False, "Cannot revoke the privileges of the last administrator."
                conn.execute("UPDATE user SET IsAdmin = ?, UpdateTime = ? WHERE StudentId = ?",
                             (1 if is_admin else 0, _now(), student_id))
        except sqlite3.Error as exc:
            log_error("set_user_role", str(exc))
            return False, "A database error occurred. The role was not changed."
        role = "administrator" if is_admin else "regular user"
        log_operation("set_user_role", student_id, f"role set to {role}")
        return True, f"User {student_id} is now a {role}."

    def delete_user(self, student_id):
        student_id = _clean(student_id) or ""
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if user is None:
                    return False, "User not found."
                if int(user["IsAdmin"] or 0) == 1:
                    admins = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
                    if admins and int(admins["cnt"]) <= 1:
                        return False, "Cannot delete the last administrator account."
                active = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (student_id,),
                )
                if active and int(active["cnt"]) > 0:
                    return False, "This user still has active loans or reservations. Return books and cancel reservations first."
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except sqlite3.Error as exc:
            log_error("delete_user", str(exc))
            return False, "A database error occurred. The user was not deleted."
        log_operation("delete_user", student_id, "user account deleted")
        return True, f"User {student_id} and related circulation history were deleted."

    def ensure_default_admin(self) -> bool:
        """Create the default administrator if no administrator exists. Returns True when created."""
        now = _now()
        try:
            with db_manager.transaction() as conn:
                admins = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
                if admins and int(admins["cnt"]) > 0:
                    return False
                existing = fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
                if existing:
                    conn.execute("UPDATE user SET IsAdmin = 1, UpdateTime = ? WHERE StudentId = ?",
                                 (now, DEFAULT_ADMIN_ID))
                else:
                    conn.execute(
                        "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime) "
                        "VALUES (?, ?, ?, 1, NULL, ?, ?)",
                        (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME,
                         encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD), now, now),
                    )
        except sqlite3.Error as exc:
            log_error("ensure_default_admin", str(exc))
            return False
        log_system_event("bootstrap_admin", f"default administrator '{DEFAULT_ADMIN_ID}' created")
        return True


user_service = UserService()
