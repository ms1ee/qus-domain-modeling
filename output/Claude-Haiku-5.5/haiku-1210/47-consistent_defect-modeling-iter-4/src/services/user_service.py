"""User account management service (CRUD and privilege settings)."""
from models.user import User
from services.auth_service import current_operator
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class UserService:
    """Creates, reads, updates and deletes user accounts."""

    # ----- creation ----------------------------------------------------------
    def create_user(self, student_id, name, password, tel=None, is_admin=0):
        """Validate and insert a user. Returns (success, message)."""
        checks = [
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ]
        for ok, message in checks:
            if not ok:
                return False, message
        sid = student_id.strip()
        clean_name = name.strip()
        clean_tel = tel.strip() if tel and tel.strip() else None
        try:
            if self.get_user_by_id(sid) is not None:
                return False, "This student ID is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime) "
                "VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                (sid, clean_name, encryptor.md5_hash(password), 1 if is_admin else 0, clean_tel),
            )
        except DatabaseError:
            return False, "Unable to save the user right now. Please try again later."
        role = "administrator" if is_admin else "regular user"
        log_operation("user_create", current_operator(), f"student_id={sid}, role={role}")
        return True, f"User '{sid}' created."

    def register_user(self, student_id, name, password, tel=None):
        """Self-registration of a regular user. Returns (success, message)."""
        ok, message = self.create_user(student_id, name, password, tel, is_admin=0)
        if ok:
            return True, f"Registration successful! Your student ID is {student_id.strip()}. You can now log in."
        return False, message

    # ----- queries -----------------------------------------------------------
    def get_user_by_id(self, student_id):
        if not student_id:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (str(student_id).strip(),))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def count_users(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")
            return int(rows[0]["c"]) if rows else 0
        except DatabaseError:
            return 0

    # ----- updates -----------------------------------------------------------
    def update_user(self, student_id, name=None, tel=None):
        """Update name and/or contact. None means 'leave unchanged'."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        new_name, new_tel = user.name, user.tel
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            new_name = name.strip()
        if tel is not None:
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
            new_tel = tel.strip() or None
        try:
            db_manager.execute_update(
                "UPDATE user SET Name = ?, tel = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (new_name, new_tel, user.student_id),
            )
        except DatabaseError:
            return False, "Unable to update the user right now."
        log_operation("user_update", current_operator(), f"student_id={user.student_id}")
        return True, "User information updated."

    def change_password(self, student_id, new_password):
        ok, message = validator.validate_password(new_password)
        if not ok:
            return False, message
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        try:
            db_manager.execute_update(
                "UPDATE user SET Password = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (encryptor.md5_hash(new_password), user.student_id),
            )
        except DatabaseError:
            return False, "Unable to change the password right now."
        log_operation("password_change", current_operator(), f"student_id={user.student_id}")
        return True, "Password changed successfully."

    def _count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return int(rows[0]["c"]) if rows else 0

    def set_admin_flag(self, student_id, is_admin):
        """Grant or revoke administrator privileges. Returns (success, message)."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if user.is_administrator == bool(target):
            return True, "The user already has this privilege level."
        try:
            if not is_admin and self._count_admins() <= 1:
                return False, "At least one administrator must remain in the system."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (target, user.student_id),
            )
        except DatabaseError:
            return False, "Unable to change the privilege level right now."
        role = "administrator" if is_admin else "regular user"
        log_operation("privilege_change", current_operator(), f"student_id={user.student_id}, role={role}")
        return True, f"'{user.student_id}' is now a {role}."

    # ----- deletion ----------------------------------------------------------
    def delete_user(self, student_id):
        """Delete a user without circulation records. Returns (success, message)."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        try:
            count = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ?", (user.student_id,)
            )[0]["c"]
            if int(count) > 0:
                return False, "This user has circulation records and cannot be deleted."
            if user.is_administrator and self._count_admins() <= 1:
                return False, "The last administrator account cannot be deleted."
            db_manager.execute_update("DELETE FROM user WHERE StudentId = ?", (user.student_id,))
        except DatabaseError:
            return False, "Unable to delete the user right now."
        log_operation("user_delete", current_operator(), f"student_id={user.student_id}")
        return True, f"User '{user.student_id}' deleted."


user_service = UserService()
