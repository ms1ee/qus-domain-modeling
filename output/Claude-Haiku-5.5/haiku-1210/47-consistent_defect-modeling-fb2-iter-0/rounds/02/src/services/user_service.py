"""User account management service."""
from models.user import User
from services.errors import BusinessError
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


class UserService:
    """CRUD and permission operations for user accounts."""

    def get_user_by_id(self, student_id):
        if not isinstance(student_id, str) or not student_id.strip():
            return None
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM user WHERE StudentId = ?", (student_id.strip(),)
            )
        except DatabaseError as exc:
            log_error("get_user_by_id", str(exc))
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError as exc:
            log_error("get_all_users", str(exc))
            return []
        return [User.from_row(row) for row in rows]

    def register_user(self, student_id, name, password, tel=None):
        valid, message = validator.validate_student_id(student_id)
        if not valid:
            return False, message
        valid, message = validator.validate_name(name)
        if not valid:
            return False, message
        valid, message = validator.validate_password(password)
        if not valid:
            return False, message
        valid, message = validator.validate_tel(tel)
        if not valid:
            return False, message

        student_id = student_id.strip()
        name = name.strip()
        tel = tel.strip() if isinstance(tel, str) and tel.strip() else None

        if self.get_user_by_id(student_id) is not None:
            return False, f"Student ID '{student_id}' is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (student_id, name, encryptor.md5_hash(password), tel),
            )
        except DatabaseError:
            return False, "Registration failed due to a database error. Please try again."
        log_operation("user_register", student_id, "new account registered")
        return True, f"Registration successful! Welcome, {name} (Student ID: {student_id})."

    def update_user(self, student_id, name=None, password=None, tel=None):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."

        assignments, params, changed = [], [], []
        if name is not None:
            valid, message = validator.validate_name(name)
            if not valid:
                return False, message
            assignments.append("Name = ?")
            params.append(name.strip())
            changed.append("name")
        if password is not None:
            valid, message = validator.validate_password(password)
            if not valid:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if tel is not None:
            valid, message = validator.validate_tel(tel)
            if not valid:
                return False, message
            assignments.append("tel = ?")
            params.append(tel.strip() or None)
            changed.append("contact")
        if not assignments:
            return False, "No changes were provided."

        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(user.student_id)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                tuple(params),
            )
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("user_update", user.student_id, f"updated fields: {', '.join(changed)}")
        return True, "User information updated successfully."

    def delete_user(self, student_id):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (user.student_id,),
                ).fetchone()["c"]
                if active:
                    raise BusinessError("This user still has active loans or reservations and cannot be deleted.")
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (user.student_id,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (user.student_id,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("user_delete", user.student_id, "user account deleted")
        return True, f"User '{user.student_id}' has been deleted."

    def set_permission(self, student_id, is_admin):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if user.is_admin == target:
            return True, f"User {user.student_id} already has the role: {user.role_name}."
        try:
            if target == 0:
                admins = db_manager.execute_query(
                    "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1"
                )[0]["c"]
                if admins <= 1:
                    return False, "At least one administrator must remain in the system."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (target, user.student_id),
            )
        except DatabaseError:
            return False, "Permission change failed due to a database error."
        role = "Administrator" if target else "Regular User"
        log_operation("permission_change", user.student_id, f"role set to {role}")
        return True, f"User {user.student_id} is now a {role}."


user_service = UserService()
