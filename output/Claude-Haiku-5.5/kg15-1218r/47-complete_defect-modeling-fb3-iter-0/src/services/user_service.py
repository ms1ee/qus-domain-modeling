"""User management: registration, queries, updates, roles and deletion."""
from models.user import User
from services.auth_service import auth_service
from services.errors import BusinessRuleError
from utils.database import DB_ERRORS, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import normalize, validator


class UserService:
    """Operations on user accounts. Permission checks are done by the menus."""

    def get_user_by_id(self, student_id):
        sid = normalize(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def _count_admins(self):
        return db_manager.scalar("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        sid = normalize(student_id)
        name_value = normalize(name)
        tel_value = normalize(tel) or None
        for ok, msg in (
            validator.validate_student_id(sid),
            validator.validate_name(name_value),
            validator.validate_password(password),
            validator.validate_tel(tel_value),
        ):
            if not ok:
                return False, msg

        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, name_value, encryptor.md5_hash(password), tel_value),
            )
        except DB_ERRORS:
            return False, "Registration failed because of a database error. Please try again."
        log_operation("REGISTER", sid, f"name={name_value}")
        return True, f"Registration successful! Welcome, {name_value}. Your Student ID is {sid}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None or '' leaves a field unchanged."""
        sid = normalize(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."

        assignments, params, changes = [], [], []
        if normalize(name):
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(normalize(name))
            changes.append("name")
        if password:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changes.append("password")
        if normalize(tel):
            ok, msg = validator.validate_tel(normalize(tel))
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(normalize(tel))
            changes.append("contact")
        if not assignments:
            return False, "No changes were provided."

        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", params
            )
        except DB_ERRORS:
            return False, "Update failed because of a database error."
        log_operation("UPDATE_USER", auth_service.actor_id(), f"{sid}: {', '.join(changes)}")
        return True, f"User '{sid}' updated successfully ({', '.join(changes)})."

    def set_permission(self, student_id, is_admin):
        """Grant (True) or revoke (False) administrator privileges."""
        sid = normalize(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if user.is_admin == target:
            return True, "No change: the user already has that role."
        if user.is_admin_user and target == 0 and self._count_admins() <= 1:
            return False, "Cannot remove the last administrator."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (target, sid),
            )
        except DB_ERRORS:
            return False, "Permission update failed because of a database error."
        role = "an administrator" if target else "a regular user"
        log_operation("SET_PERMISSION", auth_service.actor_id(), f"{sid} -> {role}")
        return True, f"User '{sid}' is now {role}."

    def delete_user(self, student_id):
        """Delete a user and their circulation history. Refuses if the user has active loans."""
        sid = normalize(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if user.is_admin_user and self._count_admins() <= 1:
            return False, "Cannot delete the last administrator."
        active = db_manager.scalar(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
            "AND (BorrowState = 1 OR BookingState > 0)",
            (sid,),
        )
        if active:
            return False, "User has borrowed books or active reservations. Process returns or cancellations first."
        try:
            with db_manager.transaction() as conn:
                db_manager.update_in(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                db_manager.update_in(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
        except DB_ERRORS:
            return False, "Deletion failed because of a database error."
        log_operation("DELETE_USER", auth_service.actor_id(), f"deleted {sid}")
        return True, f"User '{sid}' has been deleted."


user_service = UserService()
