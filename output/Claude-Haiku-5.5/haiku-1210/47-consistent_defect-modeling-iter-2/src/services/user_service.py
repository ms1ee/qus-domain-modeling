"""User management: registration, lookup, update, role change and deletion."""
from models.user import User
from services.auth_service import current_operator_id
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class UserService:
    """Manages accounts in the `user` table. Permission checks are done by the menus."""

    def get_user_by_id(self, student_id):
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

    def _count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
        return int(rows[0]["cnt"]) if rows else 0

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. The password is stored as an MD5 hash."""
        checks = [
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel or ""),
        ]
        for valid, message in checks:
            if not valid:
                return False, message
        try:
            if self.get_user_by_id(student_id) is not None:
                return False, f"Student ID '{student_id}' already exists."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (student_id, name, encryptor.md5_hash(password), tel or None),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("USER_REGISTER", current_operator_id(), f"Registered user '{student_id}' ({name})")
        return True, f"Registration successful! User '{name}' (student ID: {student_id}) has been saved."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update a user's name, password and/or contact. None means 'leave unchanged'."""
        if self.get_user_by_id(student_id) is None:
            return False, f"User '{student_id}' does not exist."
        assignments, params = [], []
        if name is not None:
            valid, message = validator.validate_name(name)
            if not valid:
                return False, message
            assignments.append("Name = ?")
            params.append(name)
        if password is not None:
            valid, message = validator.validate_password(password)
            if not valid:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            valid, message = validator.validate_tel(tel)
            if not valid:
                return False, message
            assignments.append("tel = ?")
            params.append(tel or None)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                tuple(params + [student_id]),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("USER_UPDATE", current_operator_id(), f"Updated user '{student_id}'")
        return True, f"User '{student_id}' updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, f"User '{student_id}' does not exist."
        target = bool(is_admin)
        if user.is_administrator == target:
            return True, "No change: the user already has this role."
        try:
            if user.is_administrator and not target and self._count_admins() <= 1:
                return False, "Cannot remove the last administrator."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if target else 0, student_id),
            )
        except DatabaseError as exc:
            return False, str(exc)
        role = "administrator" if target else "regular user"
        log_operation("USER_ROLE_CHANGE", current_operator_id(), f"'{student_id}' set to {role}")
        return True, f"User '{student_id}' is now a {role}."

    def delete_user(self, student_id):
        """Delete a user. Refused while the user has active loans or reservations."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, f"User '{student_id}' does not exist."
        try:
            with db_manager.transaction() as tx:
                active = tx.query(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (student_id,),
                )
                if int(active[0]["cnt"]) > 0:
                    return False, ("User has active loans or reservations. "
                                   "Return the books and cancel reservations first.")
                if user.is_administrator:
                    admins = tx.query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
                    if int(admins[0]["cnt"]) <= 1:
                        return False, "Cannot delete the last administrator."
                tx.update("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                tx.update("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("USER_DELETE", current_operator_id(), f"Deleted user '{student_id}'")
        return True, f"User '{student_id}' has been deleted."


user_service = UserService()
