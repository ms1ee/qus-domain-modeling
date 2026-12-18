"""User account management: registration, lookup, update, roles and deletion."""
from models.user import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


class UserService:
    """Business operations on the user table."""

    def _fetch_user(self, student_id: str) -> User | None:
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        return User.from_row(rows[0]) if rows else None

    def get_user_by_id(self, student_id) -> User | None:
        try:
            return self._fetch_user(_clean(student_id))
        except DatabaseError:
            return None

    def get_all_users(self) -> list[User]:
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def count_users(self) -> int:
        try:
            return db_manager.get_row_count("user")
        except (DatabaseError, ValueError):
            return 0

    def has_circulation_records(self, student_id) -> bool:
        rows = db_manager.execute_query(
            "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ?", (_clean(student_id),))
        return bool(rows and rows[0]["total"])

    def register_user(self, student_id, name, password, tel=None) -> tuple[bool, str]:
        """Register a regular user. Returns (success, message)."""
        student_id = _clean(student_id)
        name = _clean(name)
        tel = _clean(tel) or None
        for valid, message in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ):
            if not valid:
                return False, message
        try:
            if self._fetch_user(student_id) is not None:
                return False, f"Student ID '{student_id}' is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (student_id, name, encryptor.md5_hash(password), tel),
            )
        except DatabaseError:
            return False, "Registration failed because of a database error. Please try again later."
        log_operation("register", student_id, f"Registered regular user '{name}'")
        return True, f"Registration successful! Your student ID is {student_id}."

    def update_user(self, student_id, name=None, password=None, tel=None) -> tuple[bool, str]:
        """Update fields that are not None. Empty name/password/tel are ignored unless tel is ''."""
        student_id = _clean(student_id)
        try:
            user = self._fetch_user(student_id)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        if user is None:
            return False, "User not found."

        assignments, params = [], []
        if _clean(name):
            valid, message = validator.validate_name(name)
            if not valid:
                return False, message
            assignments.append("Name = ?")
            params.append(_clean(name))
        if password:
            valid, message = validator.validate_password(password)
            if not valid:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            tel_text = _clean(tel)
            valid, message = validator.validate_tel(tel_text)
            if not valid:
                return False, message
            assignments.append("tel = ?")
            params.append(tel_text or None)
        if not assignments:
            return False, "No changes were provided."

        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(student_id)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params))
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("user_update", student_id, "Updated user information")
        return True, f"User '{student_id}' updated successfully."

    def set_role(self, student_id, is_admin: bool) -> tuple[bool, str]:
        student_id = _clean(student_id)
        try:
            if self._fetch_user(student_id) is None:
                return False, "User not found."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, student_id),
            )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        role = "Administrator" if is_admin else "Regular User"
        log_operation("permission_change", student_id, f"Role set to {role}")
        return True, f"User '{student_id}' is now a {role}."

    def delete_user(self, student_id) -> tuple[bool, str]:
        student_id = _clean(student_id)
        try:
            user = self._fetch_user(student_id)
            if user is None:
                return False, "User not found."
            if self.has_circulation_records(student_id):
                return False, "This user has circulation records (loans or reservations) and cannot be deleted."
            db_manager.execute_update("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("user_delete", student_id, f"Deleted user '{user.name}'")
        return True, f"User '{student_id}' deleted."


user_service = UserService()
