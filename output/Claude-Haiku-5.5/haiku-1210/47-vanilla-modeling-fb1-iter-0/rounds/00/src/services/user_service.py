"""User account management service (no permission checks; menus enforce them)."""
from typing import List, Optional

from models.user import User
from utils.database import DatabaseError, db_manager, fetch_count, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _actor() -> str:
    # Lazy import avoids a circular dependency with auth_service.
    from services.auth_service import auth_service

    user = auth_service.current_user
    return user.student_id if user else "system"


def _clean(value) -> Optional[str]:
    if value is None:
        return None
    return str(value).strip()


class UserService:
    def get_user_by_id(self, student_id) -> Optional[User]:
        student_id = _clean(student_id)
        if not student_id:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self) -> List[User]:
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(r) for r in rows]

    def count_users(self) -> int:
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"]
        except (DatabaseError, IndexError):
            return 0

    def register_user(self, student_id, name, password, tel=None):
        student_id = _clean(student_id)
        name = _clean(name)
        tel = _clean(tel) or None
        ok, err = validator.validate_student_id(student_id)
        if not ok:
            return False, err
        ok, err = validator.validate_name(name)
        if not ok:
            return False, err
        ok, err = validator.validate_password(password)
        if not ok:
            return False, err
        ok, err = validator.validate_tel(tel)
        if not ok:
            return False, err
        if self.get_user_by_id(student_id) is not None:
            return False, "This student ID is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (student_id, name, encryptor.md5_hash(password), tel),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("REGISTER", student_id, f"registered user {student_id}")
        return True, f"Registration successful. Welcome, {name}! Your student ID is {student_id}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        student_id = _clean(student_id)
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        sets, params = [], []
        if name is not None:
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            sets.append("Name = ?")
            params.append(_clean(name))
        if password is not None:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            sets.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            tel_value = _clean(tel) or None
            ok, err = validator.validate_tel(tel_value)
            if not ok:
                return False, err
            sets.append("tel = ?")
            params.append(tel_value)
        if not sets:
            return False, "No changes were provided."
        sets.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(student_id)
        try:
            db_manager.execute_update(f"UPDATE user SET {', '.join(sets)} WHERE StudentId = ?", params)
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("UPDATE_USER", _actor(), f"updated user {student_id}")
        return True, f"User {student_id} updated successfully."

    def set_admin_flag(self, student_id, is_admin: bool):
        student_id = _clean(student_id)
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, student_id),
            )
        except DatabaseError as exc:
            return False, str(exc)
        role = "administrator" if is_admin else "regular user"
        log_operation("PERMISSION_CHANGE", _actor(), f"set {student_id} to {role}")
        return True, f"User {student_id} is now a {role}."

    def delete_user(self, student_id):
        student_id = _clean(student_id) or ""
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,))
                if user is None:
                    return False, "User not found."
                active = fetch_count(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (student_id,),
                )
                if active:
                    return False, "Cannot delete: the user still has active loans or reservations."
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("DELETE_USER", _actor(), f"deleted user {student_id}")
        return True, f"User {student_id} has been deleted."


user_service = UserService()
