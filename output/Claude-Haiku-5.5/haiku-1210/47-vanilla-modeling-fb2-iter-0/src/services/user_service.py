"""User account management service."""
from models.user import User
from services.auth_service import auth_service
from utils.database import DB_ERRORS, DB_FAIL_MESSAGE, BusinessRuleError, db_manager, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


def _clean(value):
    return None if value is None else str(value).strip()


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        student_id = _clean(student_id)
        name = _clean(name)
        tel = _clean(tel) or None
        for result in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ):
            if not result[0]:
                return False, result[1]
        if self.get_user_by_id(student_id) is not None:
            return False, f"Student ID '{student_id}' already exists."
        rowcount = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (student_id, name, encryptor.md5_hash(password), tel),
        )
        if rowcount != 1:
            return False, DB_FAIL_MESSAGE
        log_operation("REGISTER", auth_service.operator_id(), f"new user {student_id}")
        return True, f"Registration successful! Student ID '{student_id}' has been created."

    def get_user_by_id(self, student_id):
        student_id = _clean(student_id)
        if not student_id:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        return [User.from_row(r) for r in
                db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")]

    def _count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return int(rows[0]["c"]) if rows else 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        student_id = _clean(student_id)
        user = self.get_user_by_id(student_id)
        if user is None:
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
            tel = _clean(tel) or None
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(tel)
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(student_id)
        rowcount = db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params))
        if rowcount < 0:
            return False, DB_FAIL_MESSAGE
        log_operation("UPDATE_USER", auth_service.operator_id(), f"student={student_id}")
        return True, "User information updated successfully."

    def delete_user(self, student_id):
        student_id = _clean(student_id)
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        if student_id == auth_service.operator_id():
            return False, "You cannot delete the account you are logged in with."
        if user.admin and self._count_admins() <= 1:
            return False, "Cannot delete the last administrator."
        try:
            with db_manager.transaction() as conn:
                active = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (student_id,),
                )["c"]
                if active:
                    raise BusinessRuleError(
                        "This user still has active loans or reservations and cannot be deleted.")
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                cursor = conn.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
                if cursor.rowcount != 1:
                    raise BusinessRuleError("User could not be removed.")
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("delete_user", str(exc))
            return False, DB_FAIL_MESSAGE
        log_operation("DELETE_USER", auth_service.operator_id(), f"deleted user {student_id}")
        return True, f"User '{student_id}' deleted successfully."

    def set_user_role(self, student_id, is_admin):
        student_id = _clean(student_id)
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        make_admin = bool(is_admin)
        if user.admin == make_admin:
            return True, f"User '{student_id}' already has the role {user.role_name}."
        if user.admin and not make_admin and self._count_admins() <= 1:
            return False, "Cannot demote the last administrator."
        rowcount = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (1 if make_admin else 0, student_id),
        )
        if rowcount < 0:
            return False, DB_FAIL_MESSAGE
        role = "Administrator" if make_admin else "Regular User"
        log_operation("SET_ROLE", auth_service.operator_id(), f"student={student_id} role={role}")
        return True, f"User '{student_id}' is now a {role}."


user_service = UserService()
