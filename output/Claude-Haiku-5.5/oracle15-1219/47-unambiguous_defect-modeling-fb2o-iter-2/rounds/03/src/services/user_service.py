"""User account management: registration, lookup, update, privileges, deletion."""
from models.user import User
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class UserService:
    def get_user_by_id(self, student_id):
        if not student_id:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def _admin_count(self):
        return db_manager.scalar("SELECT COUNT(*) FROM user WHERE IsAdmin = 1") or 0

    def register_user(self, student_id, name, password, tel=None):
        student_id = (student_id or "").strip()
        name = (name or "").strip()
        tel = (tel or "").strip() or None

        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_name(name)
        if not ok:
            return False, error
        ok, error = validator.validate_password(password)
        if not ok:
            return False, error
        ok, error = validator.validate_tel(tel)
        if not ok:
            return False, error

        if self.get_user_by_id(student_id) is not None:
            return False, f"Student ID {student_id} already exists."

        saved = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (student_id, name, encryptor.md5_hash(password), tel),
        )
        if not saved:
            return False, "Registration failed due to a database error."
        log_operation("register_user", student_id, f"name={name}")
        return True, f"Registration successful. Welcome, {name} (student ID: {student_id})."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update fields; None means 'keep current value'. Empty tel clears the contact."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."

        new_name = user.name
        new_password = user.password
        new_tel = user.tel

        if name is not None:
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            new_name = name.strip()
        if password is not None:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            new_password = encryptor.md5_hash(password)
        if tel is not None:
            new_tel = tel.strip() or None
            ok, error = validator.validate_tel(new_tel)
            if not ok:
                return False, error

        saved = db_manager.execute_update(
            "UPDATE user SET Name = ?, Password = ?, tel = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (new_name, new_password, new_tel, student_id),
        )
        if not saved:
            return False, "Update failed due to a database error."
        log_operation("update_user", student_id, "profile updated")
        return True, f"User {student_id} updated successfully."

    def set_privilege(self, student_id, is_admin):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if user.is_admin == target:
            return True, f"User {student_id} already has the {user.role_name} privilege level."
        if user.is_admin == 1 and target == 0 and self._admin_count() <= 1:
            return False, "Cannot demote the last administrator."
        saved = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (target, student_id),
        )
        if not saved:
            return False, "Update failed due to a database error."
        role = "Administrator" if target == 1 else "Regular User"
        log_operation("set_privilege", student_id, f"role={role}")
        return True, f"User {student_id} is now a {role}."

    def delete_user(self, student_id):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        if user.is_administrator and self._admin_count() <= 1:
            return False, "Cannot delete the last administrator."
        active = db_manager.scalar(
            "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
            (student_id,),
        ) or 0
        if active > 0:
            return False, "Cannot delete a user who has active loans or reservations."
        if not db_manager.execute_update("DELETE FROM user WHERE StudentId = ?", (student_id,)):
            return False, "Deletion failed due to a database error."
        log_operation("delete_user", student_id, "user deleted")
        return True, f"User {student_id} deleted."


user_service = UserService()
