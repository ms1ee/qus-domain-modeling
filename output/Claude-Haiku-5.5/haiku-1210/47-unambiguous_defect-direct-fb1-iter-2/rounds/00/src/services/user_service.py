"""User account management: registration, lookup, update, role changes and deletion."""
from services.auth_service import auth_service
from utils.database import BusinessRuleError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    def create_user_record(self, student_id, name, password_hash, tel=None, is_admin=False):
        """Insert a user whose password is already MD5-hashed."""
        student_id = _clean(student_id)
        if self.get_user_by_id(student_id):
            return False, f"Student ID '{student_id}' is already registered."
        rows = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
            (student_id, _clean(name), password_hash, 1 if is_admin else 0, _clean(tel) or None),
        )
        if rows != 1:
            return False, "Failed to save the user information. Please try again."
        return True, "User saved."

    def register_user(self, student_id, name, password, tel=None):
        student_id, name = _clean(student_id), _clean(name)
        checks = (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        )
        for ok, message in checks:
            if not ok:
                return False, message
        ok, message = self.create_user_record(student_id, name, encryptor.md5_hash(password), tel, False)
        if not ok:
            return False, message
        log_operation("REGISTER", auth_service.current_actor(), f"new regular user {student_id}")
        return True, f"Registration successful! Welcome, {name}. Your student ID is {student_id}."

    def get_user_by_id(self, student_id):
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (_clean(student_id),))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
        )

    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")
        return rows[0]["cnt"] if rows else 0

    def _admin_count(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
        return rows[0]["cnt"] if rows else 0

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update provided fields. A value of None means 'keep the current value'."""
        student_id = _clean(student_id)
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(_clean(name))
        if tel is not None:
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(_clean(tel) or None)
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        rows = db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
            tuple(params) + (student_id,),
        )
        if rows != 1:
            return False, "Update failed. Please try again."
        log_operation("UPDATE_USER", auth_service.current_actor(), f"user={student_id}")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        student_id = _clean(student_id)
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        make_admin = bool(is_admin)
        currently_admin = int(user["IsAdmin"] or 0) == 1
        if currently_admin and not make_admin and self._admin_count() <= 1:
            return False, "Cannot remove the last administrator."
        rows = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (1 if make_admin else 0, student_id),
        )
        if rows != 1:
            return False, "Role update failed. Please try again."
        log_operation("CHANGE_ROLE", auth_service.current_actor(),
                      f"user={student_id} admin={make_admin}")
        role = "an administrator" if make_admin else "a regular user"
        return True, f"{student_id} is now {role}."

    def delete_user(self, student_id):
        student_id = _clean(student_id)
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        if student_id == auth_service.current_student_id():
            return False, "You cannot delete the account you are currently logged in with."
        if int(user["IsAdmin"] or 0) == 1 and self._admin_count() <= 1:
            return False, "Cannot delete the last administrator."

        def work(tx):
            pending = tx.query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                "AND (BorrowState = 1 OR BookingState > 0)",
                (student_id,),
            )
            if pending and pending[0]["cnt"]:
                raise BusinessRuleError(
                    "This user still has active loans or reservations. Resolve them before deleting the account."
                )
            tx.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
            tx.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
            return True

        ok, result = db_manager.run_transaction(work)
        if not ok:
            return False, result
        log_operation("DELETE_USER", auth_service.current_actor(), f"user={student_id}")
        return True, f"User {student_id} has been deleted."


user_service = UserService()
