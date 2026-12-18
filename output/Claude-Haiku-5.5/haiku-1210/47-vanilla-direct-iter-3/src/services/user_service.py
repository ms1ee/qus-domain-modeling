"""User account management."""
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _actor():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        student_id = _clean(student_id)
        name = _clean(name)
        tel = _clean(tel)
        checks = [
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ]
        for ok, error in checks:
            if not ok:
                return False, error
        try:
            if self.get_user_by_id(student_id) is not None:
                return False, f"Student ID '{student_id}' is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (student_id, name, encryptor.md5_hash(password), tel),
            )
        except DatabaseError:
            return False, "Registration failed because of a database error."
        log_operation("USER_REGISTER", student_id, f"new user '{name}' registered")
        return True, (f"Registration successful! Welcome, {name}. "
                      f"You can now log in with student ID {student_id}.")

    def get_user_by_id(self, student_id):
        if student_id is None:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (str(student_id),))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
            )
        except DatabaseError:
            return []

    def _count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return rows[0]["c"] if rows else 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update the provided fields only. Returns (bool success, str message)."""
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(name.strip())
        if password is not None:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, error = validator.validate_tel(tel)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(_clean(tel))
        if not assignments:
            return False, "No changes specified."
        params.append(student_id)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
            )
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("USER_UPDATE", _actor(), f"updated user '{student_id}'")
        return True, "User information updated successfully."

    def delete_user(self, student_id, current_student_id=None):
        """Delete a user with no active loans or reservations. Returns (bool, str)."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        if current_student_id is not None and current_student_id == student_id:
            return False, "You cannot delete the account you are logged in with."
        try:
            active = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                (student_id,),
            )[0]["c"]
            if active:
                return False, f"User has {active} active loan(s) or reservation(s) and cannot be deleted."
            if int(user["IsAdmin"] or 0) == 1 and self._count_admins() <= 1:
                return False, "Cannot delete the last administrator."
            with db_manager.transaction() as cur:
                cur.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                cur.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("USER_DELETE", _actor(), f"deleted user '{student_id}'")
        return True, f"User '{student_id}' deleted."

    def set_permission(self, student_id, is_admin, current_student_id=None):
        """Grant or revoke administrator privileges. Returns (bool, str)."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        if current_student_id == student_id and not is_admin:
            return False, "You cannot remove your own administrator privileges."
        was_admin = int(user["IsAdmin"] or 0) == 1
        try:
            if was_admin and not is_admin and self._count_admins() <= 1:
                return False, "At least one administrator must remain."
            db_manager.execute_update("UPDATE user SET IsAdmin = ? WHERE StudentId = ?",
                                      (1 if is_admin else 0, student_id))
        except DatabaseError:
            return False, "Permission change failed because of a database error."
        role = "administrator" if is_admin else "regular user"
        log_operation("PERMISSION_CHANGE", _actor(), f"'{student_id}' set to {role}")
        return True, f"Permission for '{student_id}' set to {role}."


user_service = UserService()
