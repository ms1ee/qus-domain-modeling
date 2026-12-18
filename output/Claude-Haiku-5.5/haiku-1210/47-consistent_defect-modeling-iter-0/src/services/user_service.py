"""User account management: registration, lookup, update, deletion and privileges."""
from __future__ import annotations

from models.user import User
from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _clean(value: str | None) -> str | None:
    text = "" if value is None else str(value).strip()
    return text or None


class UserService:
    """CRUD operations on the user table. Permission checks happen in the menus."""

    def get_user_by_id(self, student_id: str) -> User | None:
        if not student_id:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self) -> list[User]:
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def register_user(self, student_id: str, name: str, password: str, tel: str | None = None) -> tuple[bool, str]:
        sid = (student_id or "").strip()
        name = (name or "").strip()
        tel = _clean(tel)
        for ok, msg in (
            validator.validate_student_id(sid),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ):
            if not ok:
                return False, msg
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID {sid} already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, name, encryptor.md5_hash(password), tel),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("REGISTER", sid, "new regular user registered")
        return True, f"Registration successful! Welcome, {name} (Student ID: {sid})."

    def update_user(self, student_id: str, name: str | None = None,
                    password: str | None = None, tel: str | None = None) -> tuple[bool, str]:
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        assignments: list[str] = []
        params: list = []
        if _clean(name):
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(name.strip())
        if password:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if _clean(tel):
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(_clean(tel))
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(student_id)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("UPDATE_USER", student_id, "user information updated")
        return True, "User information updated successfully."

    def delete_user(self, student_id: str, operator_id: str | None = None) -> tuple[bool, str]:
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        if operator_id is not None and operator_id == student_id:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as tx:
                records = tx.one("SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ?", (student_id,))
                if records and records["c"] > 0:
                    raise BusinessRuleError("This user has circulation records and cannot be deleted.")
                if user.is_admin:
                    admins = tx.one("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")["c"]
                    if admins <= 1:
                        raise BusinessRuleError("The last administrator account cannot be deleted.")
                tx.update("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("DELETE_USER", operator_id, f"deleted user {student_id}")
        return True, f"User {student_id} deleted."

    def set_user_role(self, student_id: str, is_admin: bool, operator_id: str | None = None) -> tuple[bool, str]:
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if operator_id is not None and operator_id == student_id and target == 0:
            return False, "You cannot remove your own administrator privilege."
        if user.is_admin == bool(target):
            return True, "No change: the user already has this privilege level."
        try:
            with db_manager.transaction() as tx:
                if user.is_admin and target == 0:
                    admins = tx.one("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")["c"]
                    if admins <= 1:
                        raise BusinessRuleError("At least one administrator must remain.")
                tx.update(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (target, student_id),
                )
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        role = "Administrator" if target else "Regular user"
        log_operation("CHANGE_ROLE", operator_id or student_id, f"user {student_id} set to {role}")
        return True, f"Privilege level of {student_id} changed to {role}."


user_service = UserService()
