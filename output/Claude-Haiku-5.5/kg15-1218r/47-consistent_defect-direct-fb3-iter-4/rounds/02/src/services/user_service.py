"""User account services: registration, lookup, update, permissions and deletion."""
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _clean(value):
    return "" if value is None else str(value).strip()


def _actor():
    return auth_service.current_student_id() or "guest"


class UserService:
    def get_user_by_id(self, student_id):
        student_id = _clean(student_id)
        if not student_id:
            return None
        try:
            rows = db_manager.execute_query(
                f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (student_id,)
            )
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def count_users(self):
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"])
        except DatabaseError:
            return 0

    def register_user(self, student_id, name, password, tel=None):
        student_id = _clean(student_id)
        name = _clean(name)
        tel = _clean(tel)
        for ok, error in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ):
            if not ok:
                return False, error
        if self.get_user_by_id(student_id) is not None:
            return False, "This student ID is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (student_id, name, encryptor.md5_hash(password), tel or None),
            )
        except DatabaseError:
            return False, "Registration failed due to a database error."
        log_operation("register user", _actor(), f"Registered user {student_id} ({name})")
        return True, f"Registration successful! Your student ID is {student_id}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        student_id = _clean(student_id)
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            text = _clean(name)
            ok, error = validator.validate_name(text)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(text)
        if password:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            text = _clean(tel)
            ok, error = validator.validate_tel(text)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(text or None)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(student_id)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", params
            )
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("update user", _actor(), f"Updated user {student_id}")
        return True, f"User {student_id} updated successfully."

    def set_permission(self, student_id, is_admin):
        student_id = _clean(student_id)
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        if student_id == _actor():
            return False, "You cannot change your own permission level."
        new_value = 1 if is_admin else 0
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (new_value, student_id),
            )
        except DatabaseError:
            return False, "Permission change failed due to a database error."
        role = "an administrator" if is_admin else "a regular user"
        log_operation("change permission", _actor(), f"Set {student_id} to {role}")
        return True, f"{student_id} is now {role}."

    def delete_user(self, student_id):
        student_id = _clean(student_id)
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        if student_id == _actor():
            return False, "You cannot delete the account you are logged in with."
        try:
            records = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ?", (student_id,)
            )[0]["c"]
            if records > 0:
                return False, "Cannot delete a user who has circulation records."
            db_manager.execute_update("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("delete user", _actor(), f"Deleted user {student_id}")
        return True, f"User {student_id} deleted."


user_service = UserService()
