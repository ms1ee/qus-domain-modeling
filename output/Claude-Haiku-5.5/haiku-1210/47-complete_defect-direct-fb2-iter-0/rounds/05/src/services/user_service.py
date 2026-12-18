"""User account management service."""
from services.auth_service import current_operator_id
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

USER_PUBLIC_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    """CRUD operations and role management for user accounts."""

    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query(
            f"SELECT {USER_PUBLIC_COLUMNS} FROM user WHERE StudentId = ?", (sid,)
        )
        return rows[0] if rows else None

    def _get_raw_user(self, student_id):
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (_clean(student_id),))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(f"SELECT {USER_PUBLIC_COLUMNS} FROM user ORDER BY StudentId")

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user with an MD5-hashed password. Returns (bool, str)."""
        sid = _clean(student_id)
        name_value = _clean(name)
        tel_value = _clean(tel)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        ok, error = validator.validate_name(name_value)
        if not ok:
            return False, error
        ok, error = validator.validate_password(password)
        if not ok:
            return False, error
        ok, error = validator.validate_tel(tel_value)
        if not ok:
            return False, error
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."
        ok = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (sid, name_value, encryptor.md5_hash(password), tel_value or None),
        )
        if not ok:
            return False, "Registration failed due to a database error. Please try again."
        log_operation("USER_REGISTER", current_operator_id(), f"new user={sid}")
        return True, f"Registration successful! Student ID: {sid}, Name: {name_value}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None means unchanged. Returns (bool, str)."""
        sid = _clean(student_id)
        if self._get_raw_user(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(_clean(name))
        if password is not None:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            tel_value = _clean(tel)
            ok, error = validator.validate_tel(tel_value)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(tel_value or None)
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        ok = db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
        )
        if not ok:
            return False, "Update failed due to a database error."
        log_operation("USER_UPDATE", current_operator_id(), f"user={sid}")
        return True, f"User '{sid}' updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Change the privilege level (0 = regular user, 1 = administrator). Returns (bool, str)."""
        sid = _clean(student_id)
        ok, error = validator.validate_role(is_admin)
        if not ok:
            return False, error
        new_role = int(_clean(is_admin))
        user = self._get_raw_user(sid)
        if user is None:
            return False, "User not found."
        if int(user["IsAdmin"] or 0) == new_role:
            return True, f"User '{sid}' already has this role."
        if new_role == 0:
            admins = db_manager.fetch_scalar("SELECT COUNT(*) FROM user WHERE IsAdmin = 1") or 0
            if admins <= 1:
                return False, "Cannot demote the last administrator."
        ok = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (new_role, sid),
        )
        if not ok:
            return False, "Role change failed due to a database error."
        role_name = "administrator" if new_role == 1 else "regular user"
        log_operation("USER_ROLE", current_operator_id(), f"user={sid} role={role_name}")
        return True, f"User '{sid}' is now a {role_name}."

    def delete_user(self, student_id):
        """Delete a user with no circulation records. Returns (bool, str)."""
        sid = _clean(student_id)
        user = self._get_raw_user(sid)
        if user is None:
            return False, "User not found."
        records = db_manager.fetch_scalar("SELECT COUNT(*) FROM user_book WHERE StudentId = ?", (sid,))
        if records is None:
            return False, "Deletion failed due to a database error."
        if records > 0:
            return False, "This user has circulation records (loans, returns or reservations) and cannot be deleted."
        if int(user["IsAdmin"] or 0) == 1:
            admins = db_manager.fetch_scalar("SELECT COUNT(*) FROM user WHERE IsAdmin = 1") or 0
            if admins <= 1:
                return False, "Cannot delete the last administrator."
        ok = db_manager.execute_update("DELETE FROM user WHERE StudentId = ?", (sid,))
        if not ok:
            return False, "Deletion failed due to a database error."
        log_operation("USER_DELETE", current_operator_id(), f"user={sid}")
        return True, f"User '{sid}' deleted."


user_service = UserService()
