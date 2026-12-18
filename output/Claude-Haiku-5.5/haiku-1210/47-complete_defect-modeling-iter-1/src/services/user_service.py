"""User management: registration, lookup, update, deletion and role changes."""
from models.user import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class UserService:
    """Performs user account operations. Permission checks are done by the menus."""

    def register_user(self, student_id, name, password, tel=None):
        student_id = _clean(student_id)
        name = _clean(name)
        tel = _clean(tel)
        checks = (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        )
        for ok, message in checks:
            if not ok:
                return False, message
        try:
            if self.get_user_by_id(student_id) is not None:
                return False, f"Student ID '{student_id}' is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (student_id, name, encryptor.md5_hash(password), tel),
            )
        except DatabaseError:
            return False, "Registration failed. The database is unavailable or the student ID already exists."
        log_operation("register", student_id, "Regular user account created")
        return True, f"Registration successful! Welcome, {name}. Your student ID is {student_id}."

    def get_user_by_id(self, student_id):
        student_id = _clean(student_id)
        if student_id is None:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def update_user(self, student_id, name=None, password=None, tel=None):
        student_id = _clean(student_id)
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        assignments = []
        params = []
        if name is not None:
            name = _clean(name)
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(name)
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            tel = _clean(tel)
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(tel)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(student_id)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                tuple(params),
            )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("update_user", student_id, "Profile fields updated")
        return True, f"User '{student_id}' updated successfully."

    def delete_user(self, student_id, acting_student_id=None):
        student_id = _clean(student_id)
        if student_id is None:
            return False, "Student ID cannot be empty."
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        if acting_student_id is not None and _clean(acting_student_id) == student_id:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (student_id,),
                )
                pending = int(rows[0]["cnt"])
                if pending:
                    return False, f"User has {pending} active loan(s) or reservation(s). Resolve them first."
                db_manager.update_on(conn, "DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                db_manager.update_on(conn, "DELETE FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("delete_user", student_id, "Account deleted")
        return True, f"User '{student_id}' has been deleted."

    def set_admin_role(self, student_id, is_admin):
        student_id = _clean(student_id)
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if user.is_admin == target:
            return False, f"'{student_id}' already has the role: {user.role_name}."
        try:
            if target == 0:
                rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
                if int(rows[0]["cnt"]) <= 1:
                    return False, "Cannot remove administrator rights from the last administrator."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (target, student_id),
            )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("set_role", student_id, f"is_admin={target}")
        role = "Administrator" if target else "Regular User"
        return True, f"'{student_id}' is now a {role}."


user_service = UserService()
