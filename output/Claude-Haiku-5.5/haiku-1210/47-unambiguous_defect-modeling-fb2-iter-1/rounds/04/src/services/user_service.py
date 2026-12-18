"""User account management service."""
import re

from models.user import User
from services.auth_service import auth_service
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.errors import BusinessRuleError, DatabaseError
from utils.logger import log_operation
from utils.validators import first_error, validator

_HASH_RE = re.compile(r"[0-9a-fA-F]{32}")


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


def _actor() -> str:
    current = auth_service.current_user
    return current.student_id if current else "system"


class UserService:
    def get_user_by_id(self, student_id) -> User | None:
        sid = _clean(student_id)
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
        return [User.from_row(r) for r in rows]

    def _count_admins(self) -> int:
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"])
        except DatabaseError:
            return 0

    def insert_user_record(self, student_id, name, password_hash, tel=None, is_admin=0) -> tuple[bool, str]:
        """Insert a user whose password is already hashed (used by imports)."""
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID {sid} already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, _clean(name), password_hash, 1 if is_admin else 0, _clean(tel) or None),
            )
        except DatabaseError:
            return False, "Could not save the user (database error)."
        log_operation("IMPORT_USER", _actor(), f"student_id={sid}")
        return True, f"User {sid} saved."

    def register_user(self, student_id, name, password, tel=None) -> tuple[bool, str]:
        sid = _clean(student_id)
        user_name = _clean(name)
        contact = _clean(tel)
        err = first_error(
            validator.validate_student_id(sid),
            validator.validate_name(user_name),
            validator.validate_password(password),
            validator.validate_tel(contact),
        )
        if err:
            return False, err
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID {sid} is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, user_name, encryptor.md5_hash(password), contact or None),
            )
        except DatabaseError:
            return False, "Registration failed due to a database error."
        log_operation("REGISTER_USER", _actor(), f"student_id={sid}")
        return True, f"User '{user_name}' registered successfully (Student ID: {sid})."

    def update_user(self, student_id, name=None, password=None, tel=None) -> tuple[bool, str]:
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        sets: list[str] = []
        params: list = []
        if name:
            new_name = _clean(name)
            err = first_error(validator.validate_name(new_name))
            if err:
                return False, err
            sets.append("Name = ?")
            params.append(new_name)
        if password:
            err = first_error(validator.validate_password(password))
            if err:
                return False, err
            sets.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel:
            new_tel = _clean(tel)
            err = first_error(validator.validate_tel(new_tel))
            if err:
                return False, err
            sets.append("tel = ?")
            params.append(new_tel)
        if not sets:
            return False, "No changes were provided."
        sets.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(f"UPDATE user SET {', '.join(sets)} WHERE StudentId = ?", tuple(params))
        except DatabaseError:
            return False, "Could not update the user (database error)."
        log_operation("UPDATE_USER", _actor(), f"student_id={sid} fields={len(sets) - 1}")
        return True, f"User {sid} updated successfully."

    def set_user_role(self, student_id, is_admin: bool) -> tuple[bool, str]:
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if not is_admin and user.is_admin_user and self._count_admins() <= 1:
            return False, "Cannot remove the privileges of the last administrator."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DatabaseError:
            return False, "Could not change the user's privilege level."
        log_operation("SET_ROLE", _actor(), f"student_id={sid} is_admin={int(is_admin)}")
        state = "an administrator" if is_admin else "a regular user"
        return True, f"User {sid} is now {state}."

    def delete_user(self, student_id) -> tuple[bool, str]:
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        current = auth_service.current_user
        if current is not None and current.student_id == sid:
            return False, "You cannot delete the account you are logged in with."
        if user.is_admin_user and self._count_admins() <= 1:
            return False, "Cannot delete the last administrator account."
        try:
            with db_manager.transaction() as tx:
                active = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )[0]["c"]
                if active:
                    raise BusinessRuleError(
                        f"User {sid} still has active loans or reservations. "
                        "Return books and cancel reservations first."
                    )
                tx.update("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                tx.update("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Could not delete the user due to a database error."
        log_operation("DELETE_USER", _actor(), f"student_id={sid}")
        return True, f"User {sid} ({user.name}) deleted."


user_service = UserService()
