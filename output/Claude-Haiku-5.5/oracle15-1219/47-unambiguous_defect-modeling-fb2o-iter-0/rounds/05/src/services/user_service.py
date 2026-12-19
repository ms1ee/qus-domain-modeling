"""User management service: registration, queries, updates, permissions and deletion."""
import re

from services.auth_service import auth_service
from services.errors import DB_ERROR_MESSAGE, DB_EXCEPTIONS, BusinessError
from services.queue_helper import release_queue_position
from models.entities import User
from utils.database import db_manager, fetch_all, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

HASH_RE = re.compile(r"^[0-9a-fA-F]{32}$")


class UserService:
    """Business operations on user accounts."""

    def add_user_record(self, student_id, name, password_hash, is_admin=0, tel=None):
        """Insert a user whose password is already MD5-hashed (used by registration and imports)."""
        sid = (student_id or "").strip()
        uname = (name or "").strip()
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_name(uname)
        if not ok:
            return False, err
        ok, err = validator.validate_tel(tel)
        if not ok:
            return False, err
        if int(is_admin) not in (0, 1):
            return False, "Administrator flag must be 0 (regular user) or 1 (administrator)."
        if not HASH_RE.match(password_hash or ""):
            return False, "Password storage format is invalid."
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' already exists."
        tel_value = (tel or "").strip() or None
        rows = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
            (sid, uname, password_hash, int(is_admin), tel_value),
        )
        if rows != 1:
            return False, DB_ERROR_MESSAGE
        return True, f"User '{sid}' saved."

    def register_user(self, student_id, name, password, tel=None):
        """Register a new regular user. The password is stored as an MD5 hash."""
        ok, err = validator.validate_student_id((student_id or "").strip())
        if not ok:
            return False, err
        ok, err = validator.validate_password(password)
        if not ok:
            return False, err
        ok, message = self.add_user_record(student_id, name, encryptor.md5_hash(password), 0, tel)
        if ok:
            log_operation("register", student_id.strip(), "new regular user registered")
            return True, f"Registration successful! Welcome, {name.strip()} (Student ID: {student_id.strip()})."
        return False, message

    def get_user_by_id(self, student_id):
        sid = (student_id or "").strip()
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        return [User.from_row(r) for r in db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")]

    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")
        return int(rows[0]["c"]) if rows else 0

    def count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return int(rows[0]["c"]) if rows else 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update selected fields. None means unchanged; an empty tel clears the contact."""
        sid = (student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        updates = {}
        if name is not None:
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            updates["Name"] = name.strip()
        if password:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            updates["Password"] = encryptor.md5_hash(password)
        if tel is not None:
            ok, err = validator.validate_tel(tel)
            if not ok:
                return False, err
            updates["tel"] = tel.strip() or None
        if not updates:
            return False, "No changes were provided."
        clause = ", ".join(f"{column} = ?" for column in updates)
        params = tuple(updates.values()) + (sid,)
        rows = db_manager.execute_update(
            f"UPDATE user SET {clause}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?", params
        )
        if rows != 1:
            return False, DB_ERROR_MESSAGE
        log_operation("update_user", auth_service.current_actor(), f"student={sid} fields={list(updates)}")
        return True, f"User '{sid}' updated successfully."

    def set_permission(self, student_id, is_admin):
        """Set the privilege level: 0 regular user, 1 administrator."""
        sid = (student_id or "").strip()
        if int(is_admin) not in (0, 1):
            return False, "Permission must be 0 (regular user) or 1 (administrator)."
        target = self.get_user_by_id(sid)
        if target is None:
            return False, "User not found."
        if target.is_administrator and int(is_admin) == 0 and self.count_admins() <= 1:
            return False, "Cannot demote the last administrator account."
        rows = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (int(is_admin), sid),
        )
        if rows != 1:
            return False, DB_ERROR_MESSAGE
        role = "administrator" if int(is_admin) == 1 else "regular user"
        log_operation("set_permission", auth_service.current_actor(), f"student={sid} role={role}")
        return True, f"Permission updated: '{sid}' is now a {role}."

    def delete_user(self, student_id):
        """Delete a user. Refused while the user still holds borrowed books."""
        sid = (student_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                    raise BusinessError("User not found.")
                active = fetch_one(
                    conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )["c"]
                if active:
                    raise BusinessError(
                        f"This user still has {active} borrowed book(s). They must return them first."
                    )
                reservations = fetch_all(
                    conn,
                    "SELECT BookId, BookingState FROM user_book WHERE StudentId = ? AND BookingState > 0 "
                    "ORDER BY BookingState DESC",
                    (sid,),
                )
                for item in reservations:
                    conn.execute("DELETE FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, item["BookId"]))
                    release_queue_position(conn, item["BookId"], item["BookingState"])
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessError as exc:
            return False, str(exc)
        except DB_EXCEPTIONS as exc:
            log_error("delete_user", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("delete_user", auth_service.current_actor(), f"student={sid}")
        return True, f"User '{sid}' deleted."


user_service = UserService()
