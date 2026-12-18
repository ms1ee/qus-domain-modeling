"""User management service: registration, queries, updates, permissions and deletion."""

from models.user import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class UserService:
    """Business logic for user accounts. Administrator checks are done by the menus."""

    @staticmethod
    def _key(student_id):
        return "" if student_id is None else str(student_id).strip()

    @staticmethod
    def _count(sql, params=()):
        try:
            rows = db_manager.execute_query(sql, params)
            return int(rows[0]["cnt"]) if rows else 0
        except DatabaseError:
            return 0

    def get_user_by_id(self, student_id):
        key = self._key(student_id)
        if not key:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (key,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def count_users(self):
        return self._count("SELECT COUNT(*) AS cnt FROM user")

    def count_admins(self):
        return self._count("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")

    def has_active_records(self, student_id):
        """True if the user has a current loan or a reservation in the queue."""
        return self._count(
            "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
            (self._key(student_id),),
        ) > 0

    def register_user(self, student_id, name, password, tel=None):
        """Register a new regular user. Returns (success, message)."""
        student_id = self._key(student_id)
        for ok, err in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ):
            if not ok:
                return False, err
        name = str(name).strip()
        tel_value = str(tel).strip() if tel and str(tel).strip() else None
        if self.get_user_by_id(student_id) is not None:
            return False, f"Student ID '{student_id}' is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (student_id, name, encryptor.md5_hash(password), tel_value),
            )
        except DatabaseError as exc:
            return False, exc.user_message
        log_operation("REGISTER", student_id, f"new regular user '{name}' registered")
        return True, f"Registration successful! User '{name}' (Student ID: {student_id}) has been saved."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None means 'leave unchanged'. Returns (success, message)."""
        key = self._key(student_id)
        if self.get_user_by_id(key) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if password:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, err = validator.validate_tel(tel)
            if not ok:
                return False, err
            assignments.append("tel = ?")
            params.append(str(tel).strip() or None)
        if not assignments:
            return False, "No changes were provided."
        params.append(key)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                tuple(params),
            )
        except DatabaseError as exc:
            return False, exc.user_message
        log_operation("USER_UPDATE", key, "user information updated")
        return True, f"User {key} updated successfully."

    def set_permission(self, student_id, is_admin, operator_id=None):
        """Change a user's privilege level. Returns (success, message)."""
        key = self._key(student_id)
        user = self.get_user_by_id(key)
        if user is None:
            return False, "User not found."
        target = bool(is_admin)
        if user.is_admin == target:
            return True, f"User {key} already has the role '{user.role_name}'. No change made."
        if not target:
            if operator_id and operator_id == key:
                return False, "You cannot remove your own administrator rights."
            if self.count_admins() <= 1:
                return False, "Cannot remove the last administrator."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if target else 0, key),
            )
        except DatabaseError as exc:
            return False, exc.user_message
        log_operation("PERMISSION_CHANGE", operator_id or "system", f"user={key} admin={target}")
        role = "Administrator" if target else "Regular User"
        return True, f"Permission updated: {key} is now '{role}'."

    def delete_user(self, student_id):
        """Delete a user and their circulation history. Returns (success, message)."""
        key = self._key(student_id)
        user = self.get_user_by_id(key)
        if user is None:
            return False, "User not found."
        if self.has_active_records(key):
            return False, "This user still has borrowed books or active reservations. Ask them to return or cancel first."
        if user.is_admin and self.count_admins() <= 1:
            return False, "Cannot delete the last administrator."
        try:
            with db_manager.transaction() as conn:
                db_manager.update_on(conn, "DELETE FROM user_book WHERE StudentId = ?", (key,))
                db_manager.update_on(conn, "DELETE FROM user WHERE StudentId = ?", (key,))
        except DatabaseError as exc:
            return False, exc.user_message
        log_operation("USER_DELETE", key, "user deleted")
        return True, f"User {key} ({user.name}) has been deleted."


user_service = UserService()
