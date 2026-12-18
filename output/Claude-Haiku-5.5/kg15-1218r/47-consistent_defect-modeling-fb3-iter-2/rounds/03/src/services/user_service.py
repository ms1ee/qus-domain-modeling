"""User account management: registration, lookup, update, deletion and permissions."""

from models.user import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import clean_text, validator

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def _actor() -> str:
    # Imported lazily to avoid a circular import (auth_service depends on this module).
    from services.auth_service import auth_service

    return auth_service.current_actor()


class UserService:
    """Business logic for user accounts."""

    def register_user(self, student_id, name, password, tel=None) -> tuple[bool, str]:
        sid = clean_text(student_id)
        user_name = clean_text(name)
        contact = clean_text(tel) or None
        for ok, message in (
            validator.validate_student_id(sid),
            validator.validate_name(user_name),
            validator.validate_password(password),
            validator.validate_tel(contact),
        ):
            if not ok:
                return False, message
        try:
            if self.get_user_by_id(sid) is not None:
                return False, f"Student ID '{sid}' is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, user_name, encryptor.md5_hash(password), contact),
            )
        except DatabaseError:
            return False, "Registration failed due to a database error. Please try again."
        log_operation("REGISTER", sid, f"New user registered: name={user_name}")
        return True, f"Registration successful! Welcome, {user_name} (student ID: {sid})."

    def get_user_by_id(self, student_id) -> User | None:
        sid = clean_text(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self) -> list[User]:
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def count_users(self) -> int:
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS total FROM user")[0]["total"])
        except DatabaseError:
            return 0

    def authenticate(self, student_id, password) -> User | None:
        user = self.get_user_by_id(student_id)
        if user is None or password is None:
            return None
        if user.password == encryptor.md5_hash(password):
            return user
        return None

    def update_user(self, student_id, name=None, password=None, tel=None) -> tuple[bool, str]:
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        assignments, params = [], []
        if name:
            new_name = clean_text(name)
            ok, message = validator.validate_name(new_name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(new_name)
        if password:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            new_tel = clean_text(tel)
            ok, message = validator.validate_tel(new_tel)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(new_tel or None)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(user.studentId)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
            )
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("UPDATE_USER", _actor(), f"student_id={user.studentId}")
        return True, f"User '{user.studentId}' updated successfully."

    def _delete_in_transaction(self, conn, sid: str) -> tuple[bool, str]:
        active = conn.execute(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
            (sid,),
        ).fetchone()["c"]
        if active:
            return False, (f"User '{sid}' still has {active} active loan(s) or reservation(s). "
                           "They must be returned or cancelled first.")
        conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
        conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        return True, f"User '{sid}' and their circulation records were deleted."

    def delete_user(self, student_id) -> tuple[bool, str]:
        sid = clean_text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                ok, message = self._delete_in_transaction(conn, sid)
        except DatabaseError:
            return False, "User deletion failed due to a database error."
        if ok:
            log_operation("DELETE_USER", _actor(), f"student_id={sid}")
        return ok, message

    def set_permission(self, student_id, is_admin: bool) -> tuple[bool, str]:
        sid = clean_text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DatabaseError:
            return False, "Permission update failed due to a database error."
        role = "Administrator" if is_admin else "Regular user"
        log_operation("SET_PERMISSION", _actor(), f"student_id={sid}, role={role}")
        return True, f"Permission updated: '{sid}' is now a {role}."

    def ensure_default_admin(self) -> bool:
        """Guarantee at least one administrator exists. Returns True when one was created or promoted."""
        try:
            admins = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]
            if admins:
                return False
            if self.get_user_by_id(DEFAULT_ADMIN_ID) is not None:
                db_manager.execute_update(
                    "UPDATE user SET IsAdmin = 1, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (DEFAULT_ADMIN_ID,),
                )
            else:
                db_manager.execute_update(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
            log_system_event("DEFAULT_ADMIN", f"Administrator '{DEFAULT_ADMIN_ID}' ensured")
            return True
        except DatabaseError as exc:
            log_error("DEFAULT_ADMIN", str(exc))
            return False


user_service = UserService()
