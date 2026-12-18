"""User account management: registration, CRUD, permissions."""
import re

from models.entities import User
from services.auth_service import auth_service
from utils.database import db_manager, fetch_one, DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

HASH_RE = re.compile(r"[0-9a-fA-F]{32}")
DB_ERROR_MSG = "A database error occurred. Please try again (details were logged)."


def _clean(value):
    return None if value is None else str(value).strip()


class UserService:
    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(r) for r in rows]

    def count_users(self):
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"])
        except DatabaseError:
            return 0

    def count_admins(self):
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"])
        except DatabaseError:
            return 0

    def add_user(self, student_id, name, password, tel=None, is_admin=0, password_is_hash=False):
        """Create an account. Returns (success, message). Passwords are stored as MD5 hashes."""
        sid = _clean(student_id)
        name_c = _clean(name)
        tel_c = _clean(tel) or None
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_name(name_c)
        if not ok:
            return False, msg
        ok, msg = validator.validate_tel(tel_c)
        if not ok:
            return False, msg
        if password_is_hash:
            if not HASH_RE.fullmatch(password or ""):
                return False, "Invalid password hash."
            stored = password.lower()
        else:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            stored = encryptor.md5_hash(password)
        if is_admin not in (0, 1):
            return False, "Administrator flag must be 0 or 1."
        if self.get_user_by_id(sid) is not None:
            return False, "This student ID is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, name_c, stored, int(is_admin), tel_c),
            )
        except DatabaseError:
            return False, "Registration failed: this student ID may already exist."
        log_operation("ADD_USER", auth_service.actor_id(), f"student_id={sid} admin={int(is_admin)}")
        return True, f"Registration successful! Student ID {sid} ({name_c}) has been saved."

    def register_user(self, student_id, name, password, tel=None):
        """Self-registration. The very first account becomes the administrator."""
        first = self.count_admins() == 0
        ok, msg = self.add_user(student_id, name, password, tel, is_admin=1 if first else 0)
        if ok and first:
            msg += " This is the first account, so it has been granted administrator privileges."
        return ok, msg

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        new_name, new_pwd, new_tel = user.name, user.password, user.tel
        if name is not None:
            name_c = _clean(name)
            ok, msg = validator.validate_name(name_c)
            if not ok:
                return False, msg
            new_name = name_c
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            new_pwd = encryptor.md5_hash(password)
        if tel is not None:
            tel_c = _clean(tel) or None
            ok, msg = validator.validate_tel(tel_c)
            if not ok:
                return False, msg
            new_tel = tel_c
        try:
            db_manager.execute_update(
                "UPDATE user SET Name = ?, Password = ?, tel = ? WHERE StudentId = ?",
                (new_name, new_pwd, new_tel, sid),
            )
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("UPDATE_USER", auth_service.actor_id(), f"student_id={sid}")
        return True, f"User {sid} updated successfully."

    def set_permission(self, student_id, is_admin):
        """Grant or revoke administrator privileges."""
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if user.isAdmin == target:
            return True, "No change: the user already has that role."
        if target == 0 and self.count_admins() <= 1:
            return False, "At least one administrator must remain in the system."
        try:
            db_manager.execute_update("UPDATE user SET IsAdmin = ? WHERE StudentId = ?", (target, sid))
        except DatabaseError:
            return False, DB_ERROR_MSG
        auth_service.refresh()
        log_operation("SET_PERMISSION", auth_service.actor_id(), f"student_id={sid} admin={target}")
        role = "an administrator" if target else "a regular user"
        return True, f"{sid} is now {role}."

    def delete_user(self, student_id):
        """Delete an account with no active loans or reservations."""
        sid = _clean(student_id)
        cu = auth_service.current_user
        if cu is not None and cu.studentId == sid:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
                if row is None:
                    return False, "User not found."
                user = User.from_row(row)
                active = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )["c"]
                if active:
                    return False, ("This user still has active loans or reservations. "
                                   "Return books or cancel reservations first.")
                admins = fetch_one(conn, "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")["c"]
                if user.isAdmin and admins <= 1:
                    return False, "Cannot delete the last administrator."
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("DELETE_USER", auth_service.actor_id(), f"student_id={sid}")
        return True, f"User {sid} has been deleted."


user_service = UserService()
