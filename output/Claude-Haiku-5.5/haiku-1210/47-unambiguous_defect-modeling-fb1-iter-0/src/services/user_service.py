"""User account management: registration, lookup, updates, roles and deletion."""
from models.entities import User
from services.auth_service import auth_service
from utils.database import BusinessError, DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def _clean(value):
    return "" if value is None else str(value).strip()


def _actor():
    user = auth_service.current_user
    return user.student_id if user else "system"


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        sid = _clean(student_id)
        name_value = _clean(name)
        tel_value = _clean(tel) or None
        checks = [
            validator.validate_student_id(sid),
            validator.validate_name(name_value),
            validator.validate_password(password),
            validator.validate_tel(tel_value),
        ]
        for ok, message in checks:
            if not ok:
                return False, message
        try:
            if self.get_user_by_id(sid) is not None:
                return False, f"Student ID '{sid}' already exists: this student ID is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, name_value, encryptor.md5_hash(password), tel_value),
            )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("register", _actor(), f"new user={sid}")
        return True, f"Registration successful. Welcome, {name_value}!"

    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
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

    def update_user_info(self, student_id, name=None, tel=None, password=None):
        """Update selected fields of a user. None means 'leave unchanged'."""
        sid = _clean(student_id)
        assignments, params = [], []
        if name is not None:
            value = _clean(name)
            ok, message = validator.validate_name(value)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(value)
        if tel is not None:
            value = _clean(tel)
            ok, message = validator.validate_tel(value)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(value or None)
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were provided."
        try:
            if self.get_user_by_id(sid) is None:
                return False, "User not found."
            params.append(sid)
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)}, "
                "UpdateTime = datetime('now','localtime') WHERE StudentId = ?",
                params,
            )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("update_user", _actor(), f"user={sid} fields={len(assignments)}")
        return True, "User information updated."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges."""
        sid = _clean(student_id)
        try:
            with db_manager.transaction() as tx:
                user = tx.one("SELECT * FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError("User not found.")
                if not is_admin and user["IsAdmin"]:
                    admins = tx.one("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")["c"]
                    if admins <= 1:
                        raise BusinessError("Cannot demote the last administrator.")
                tx.update(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = datetime('now','localtime') WHERE StudentId = ?",
                    (1 if is_admin else 0, sid),
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("set_role", _actor(), f"user={sid} admin={bool(is_admin)}")
        return True, "User role updated."

    def delete_user(self, student_id):
        """Delete a user. Refused while the user has loans or reservations."""
        sid = _clean(student_id)
        try:
            with db_manager.transaction() as tx:
                user = tx.one("SELECT * FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError("User not found.")
                active = tx.one(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)", (sid,))["c"]
                if active:
                    raise BusinessError(
                        f"Cannot delete: the user has {active} active loan(s) or reservation(s).")
                if user["IsAdmin"]:
                    admins = tx.one("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")["c"]
                    if admins <= 1:
                        raise BusinessError("Cannot delete the last administrator.")
                tx.update("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                tx.update("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("delete_user", _actor(), f"user={sid}")
        return True, "User deleted."


user_service = UserService()
