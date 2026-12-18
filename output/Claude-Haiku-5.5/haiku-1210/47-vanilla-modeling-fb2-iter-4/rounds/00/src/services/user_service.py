"""User account management service."""
from models.entities import User
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

DB_ERROR_MSG = "A database error occurred. Please try again later."


class UserService:
    """CRUD operations on user accounts. Permission checks are done by the menus."""

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        for ok, msg in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ):
            if not ok:
                return False, msg
        tel = (tel or "").strip() or None
        try:
            if self.get_user_by_id(student_id) is not None:
                return False, "This student ID is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (student_id, name.strip(), encryptor.md5_hash(password), tel),
            )
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("REGISTER", student_id, "New user registered")
        return True, "Registration successful! Your account has been created."

    def get_user_by_id(self, student_id):
        """Return the User with the given student ID, or None."""
        if not student_id:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        """Return all users ordered by student ID."""
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(r) for r in rows]

    def count_users(self):
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"])
        except DatabaseError:
            return 0

    def count_admins(self):
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"])
        except DatabaseError:
            return 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None means 'keep'. Returns (success, message)."""
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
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
        if tel is not None:
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(tel.strip() or None)
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(student_id)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
            )
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("UPDATE_USER", auth_service.actor_id(), f"Updated profile of {student_id}")
        return True, f"User {student_id} updated successfully."

    def set_admin_flag(self, student_id, is_admin):
        """Change the privilege level of a user. Returns (success, message)."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        flag = 1 if is_admin else 0
        if user.is_admin == flag:
            return True, "No change: the user already has this privilege level."
        if not flag and self.count_admins() <= 1:
            return False, "At least one administrator must remain in the system."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (flag, student_id),
            )
        except DatabaseError:
            return False, DB_ERROR_MSG
        role = "Administrator" if flag else "Regular User"
        log_operation("SET_PRIVILEGE", auth_service.actor_id(), f"{student_id} -> {role}")
        return True, f"Privilege of {student_id} changed to {role}."

    def delete_user(self, student_id):
        """Delete a user. Active loans or reservations block deletion. Returns (success, message)."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        try:
            active = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                (student_id,),
            )[0]["c"]
            if active:
                return False, "User has active loans or reservations. Return books and cancel reservations first."
            if user.is_admin and self.count_admins() <= 1:
                return False, "The last administrator account cannot be deleted."
            with db_manager.transaction() as tx:
                tx.update("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                tx.update("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("DELETE_USER", auth_service.actor_id(), f"Deleted user {student_id}")
        return True, f"User {student_id} has been deleted."


user_service = UserService()
