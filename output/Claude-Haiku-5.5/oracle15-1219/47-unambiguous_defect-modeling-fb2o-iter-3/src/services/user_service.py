"""User management service: registration, lookup, update, role changes and deletion."""

from typing import List, Optional, Tuple

from models.user import User
from services.book_service import cancel_reservation_tx
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class UserService:
    """Business logic for user accounts."""

    @staticmethod
    def _validate_profile(student_id, name, password, tel) -> Tuple[bool, str]:
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return ok, msg
        ok, msg = validator.validate_name(name)
        if not ok:
            return ok, msg
        ok, msg = validator.validate_password(password)
        if not ok:
            return ok, msg
        return validator.validate_tel(tel)

    @staticmethod
    def _clean_tel(tel) -> Optional[str]:
        if tel is None:
            return None
        text = str(tel).strip()
        return text or None

    def _create(self, student_id, name, password, tel, is_admin, success_message) -> Tuple[bool, str]:
        ok, msg = self._validate_profile(student_id, name, password, tel)
        if not ok:
            return False, msg
        sid = str(student_id).strip()
        clean_name = str(name).strip()
        clean_tel = self._clean_tel(tel)
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is not None:
                    return False, "This student ID is already registered."
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime) "
                    "VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                    (sid, clean_name, encryptor.md5_hash(password), is_admin, clean_tel),
                )
        except DatabaseError:
            return False, "Could not save the user because of a database error. Please try again."
        log_operation("USER_CREATE", sid, f"role={'administrator' if is_admin else 'regular user'}")
        return True, f"{success_message} Welcome, {clean_name}! Student ID: {sid}."

    def register_user(self, student_id, name, password, tel=None) -> Tuple[bool, str]:
        """Register a regular user account."""
        return self._create(student_id, name, password, tel, 0, "Registration successful.")

    def create_user(self, student_id, name, password, tel=None, is_admin=0) -> Tuple[bool, str]:
        """Create an account with a chosen role (administrator operation)."""
        if is_admin not in (0, 1):
            return False, "Role must be 0 (regular user) or 1 (administrator)."
        return self._create(student_id, name, password, tel, is_admin, "User created successfully.")

    def get_user_by_id(self, student_id) -> Optional[User]:
        sid = "" if student_id is None else str(student_id).strip()
        if not sid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self) -> List[User]:
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def get_user_count(self) -> int:
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")
        except DatabaseError:
            return 0
        return int(rows[0]["c"]) if rows else 0

    def update_user(self, student_id, name=None, password=None, tel=None) -> Tuple[bool, str]:
        """Update selected fields; parameters left as None are not changed."""
        sid = "" if student_id is None else str(student_id).strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(self._clean_tel(tel))
        if not assignments:
            return False, "No changes were provided."
        sql = f"UPDATE user SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?"
        params.append(sid)
        try:
            db_manager.execute_update(sql, params)
        except DatabaseError:
            return False, "Could not update the user because of a database error."
        log_operation("USER_UPDATE", sid, f"fields={len(assignments)}")
        return True, "User information was updated successfully."

    def set_admin_flag(self, student_id, is_admin) -> Tuple[bool, str]:
        """Change a user's privilege level (0 regular, 1 administrator)."""
        try:
            flag = int(str(is_admin).strip())
        except ValueError:
            return False, "Role must be 0 (regular user) or 1 (administrator)."
        if flag not in (0, 1):
            return False, "Role must be 0 (regular user) or 1 (administrator)."
        sid = "" if student_id is None else str(student_id).strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (flag, sid))
        except DatabaseError:
            return False, "Could not change the role because of a database error."
        log_operation("ROLE_CHANGE", sid, f"is_admin={flag}")
        label = "administrator" if flag == 1 else "regular user"
        return True, f"Role updated: user {sid} is now a {label}."

    def delete_user(self, student_id) -> Tuple[bool, str]:
        """Delete a user. Users with unreturned books cannot be deleted."""
        sid = "" if student_id is None else str(student_id).strip()
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    return False, "User not found."
                active = int(conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,)).fetchone()["c"])
                if active > 0:
                    return False, f"Cannot delete: the user still has {active} unreturned book(s)."
                reservations = conn.execute(
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0",
                    (sid,)).fetchall()
                for item in reservations:
                    cancel_reservation_tx(conn, sid, item["BookId"])
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Could not delete the user because of a database error."
        log_operation("USER_DELETE", sid, "account deleted")
        return True, f"User {sid} was deleted successfully."


user_service = UserService()
