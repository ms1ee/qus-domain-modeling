"""User account management service."""
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class UserService:
    """Creates, reads, updates and deletes user accounts."""

    def get_user_by_id(self, student_id):
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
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

    def register_user(self, student_id, name, password, tel=None):
        valid, error = validator.validate_student_id(student_id)
        if not valid:
            return False, error
        valid, error = validator.validate_name(name)
        if not valid:
            return False, error
        valid, error = validator.validate_password(password)
        if not valid:
            return False, error
        if tel:
            valid, error = validator.validate_tel(tel)
            if not valid:
                return False, error
        if self.get_user_by_id(student_id) is not None:
            return False, "This student ID is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (student_id, name, encryptor.md5_hash(password), tel or None),
            )
        except DatabaseError:
            return False, "Registration failed because of a database error."
        log_operation("REGISTER", student_id, "New user account created")
        return True, "Registration successful. You can now log in with your student ID."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update fields that are not None. Pass tel="" to clear the contact."""
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            valid, error = validator.validate_name(name)
            if not valid:
                return False, error
            assignments.append("Name = ?")
            params.append(name)
        if password is not None:
            valid, error = validator.validate_password(password)
            if not valid:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            if tel == "":
                assignments.append("tel = NULL")
            else:
                valid, error = validator.validate_tel(tel)
                if not valid:
                    return False, error
                assignments.append("tel = ?")
                params.append(tel)
        if not assignments:
            return False, "Nothing to update."
        params.append(student_id)
        sql = f"UPDATE user SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?"
        try:
            db_manager.execute_update(sql, tuple(params))
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("USER_UPDATE", student_id, "User information modified")
        return True, "User information updated successfully."

    def set_admin_flag(self, student_id, is_admin):
        """Grant or revoke administrator rights."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        try:
            if not is_admin and user["IsAdmin"] == 1:
                admins = db_manager.execute_query("SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")
                if admins[0]["total"] <= 1:
                    return False, "At least one administrator must remain in the system."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, student_id),
            )
        except DatabaseError:
            return False, "Permission change failed because of a database error."
        log_operation("PERMISSION_CHANGE", student_id, f"Administrator rights set to {bool(is_admin)}")
        return True, "User permission updated."

    def delete_user(self, student_id):
        """Delete a user and their history. Users with active loans or reservations are refused."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                active = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (student_id,),
                ).fetchone()["total"]
                if active:
                    return False, "This user still has borrowed books or reservations and cannot be deleted."
                if user["IsAdmin"] == 1:
                    admins = conn.execute("SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1").fetchone()["total"]
                    if admins <= 1:
                        return False, "The last administrator cannot be deleted."
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("USER_DELETE", student_id, "User account deleted")
        return True, f"User '{student_id}' deleted."


user_service = UserService()
