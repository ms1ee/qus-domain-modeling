"""User account management service (CRUD, permissions)."""

from models.entities import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class UserService:
    """Create, read, update and delete user accounts."""

    def register_user(self, student_id, name, password, tel=None):
        checks = (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        )
        for valid, error in checks:
            if not valid:
                return False, error
        sid = student_id.strip()
        clean_name = name.strip()
        clean_tel = tel.strip() if tel and tel.strip() else None
        try:
            if self.get_user_by_id(sid) is not None:
                return False, f"Student ID '{sid}' is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, clean_name, encryptor.md5_hash(password), clean_tel),
            )
        except DatabaseError:
            return False, "Registration failed because of a database error. Please try again."
        log_operation("register", sid, f"registered user '{clean_name}'")
        return True, f"Registration successful! Welcome, {clean_name}. Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        sid = str(student_id or "").strip()
        if not sid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self) -> list:
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def update_user(self, student_id, name=None, password=None, tel=None):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        assignments, params, changed = [], [], []
        if name is not None:
            valid, error = validator.validate_name(name)
            if not valid:
                return False, error
            assignments.append("Name = ?")
            params.append(name.strip())
            changed.append("name")
        if password is not None:
            valid, error = validator.validate_password(password)
            if not valid:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if tel is not None:
            valid, error = validator.validate_tel(tel)
            if not valid:
                return False, error
            assignments.append("tel = ?")
            params.append(tel.strip() or None)
            changed.append("contact")
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(user.student_id)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params))
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("update_user", user.student_id, f"updated {', '.join(changed)}")
        return True, "User information updated successfully."

    def delete_user(self, student_id):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        sid = user.student_id
        try:
            with db_manager.transaction() as tx:
                active = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,))[0]["c"]
                if active:
                    return False, f"Cannot delete: the user still has {active} unreturned book(s)."
                reserved = tx.query(
                    "SELECT DISTINCT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0",
                    (sid,))
                tx.update("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                for row in reserved:
                    tx.renumber_queue(row["BookId"])
                tx.update("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("delete_user", sid, "user account deleted")
        return True, f"User '{sid}' deleted successfully."

    def set_admin(self, student_id, is_admin: bool):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        if not is_admin and user.is_admin_user:
            try:
                admins = db_manager.execute_query(
                    "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]
            except DatabaseError:
                return False, "Database error while checking administrators."
            if admins <= 1:
                return False, "At least one administrator must remain."
        flag = 1 if is_admin else 0
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (flag, user.student_id))
        except DatabaseError:
            return False, "Permission change failed because of a database error."
        role = "administrator" if flag else "regular user"
        log_operation("change_permission", user.student_id, f"role set to {role}")
        return True, f"Permission for '{user.student_id}' changed to {role}."


user_service = UserService()
