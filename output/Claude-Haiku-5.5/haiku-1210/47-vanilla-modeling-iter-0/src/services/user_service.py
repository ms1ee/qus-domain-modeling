"""User account management: registration, lookup, update, roles and deletion."""
from models.entities import User
from services.errors import BusinessRuleError
from utils.database import db_manager, DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator, clean_text

USER_COLUMNS = "StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime"


class UserService:
    """Business operations on user accounts. Permission checks happen in the menus."""

    def get_user_by_id(self, student_id):
        student_id = clean_text(student_id)
        if not student_id:
            return None
        rows = db_manager.execute_query(
            f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (student_id,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def register_user(self, student_id, name, password, tel=None):
        student_id = clean_text(student_id)
        name = clean_text(name)
        tel = clean_text(tel) or None
        for ok, message in (validator.validate_student_id(student_id),
                            validator.validate_name(name),
                            validator.validate_password(password),
                            validator.validate_tel(tel or "")):
            if not ok:
                return False, message
        if self.get_user_by_id(student_id) is not None:
            return False, f"Student ID '{student_id}' already exists."
        result = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (student_id, name, encryptor.md5_hash(password), tel),
        )
        if result is None:
            return False, "Registration failed due to a database error."
        log_operation("REGISTER", student_id, f"new user registered: {name}")
        return True, f"Registration successful! Welcome, {name}. Your student ID is {student_id}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        student_id = clean_text(student_id)
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            name = clean_text(name)
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(name)
        if password is not None and str(password) != "":
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            tel = clean_text(tel)
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(tel or None)
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(student_id)
        result = db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params))
        if result is None:
            return False, "Update failed due to a database error."
        log_operation("UPDATE_USER", student_id, "user information modified")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        student_id = clean_text(student_id)
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        value = 1 if is_admin else 0
        result = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (value, student_id))
        if result is None:
            return False, "Role update failed due to a database error."
        role = "administrator" if value else "regular user"
        log_operation("SET_ROLE", student_id, f"role changed to {role}")
        return True, f"User {student_id} is now a {role}."

    def delete_user(self, student_id):
        student_id = clean_text(student_id)
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)", (student_id,)).fetchone()
                if int(row["n"] or 0) > 0:
                    raise BusinessRuleError(
                        "This user still has active loans or reservations and cannot be deleted.")
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("DELETE_USER", student_id, "user account deleted")
        return True, f"User {student_id} deleted successfully."


user_service = UserService()
