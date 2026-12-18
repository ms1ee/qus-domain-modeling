"""User account service: registration, lookup, update, role and deletion."""

from services.auth_service import auth_service
from services.errors import BusinessRuleError
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

PUBLIC_FIELDS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _operator():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


def _strip(value):
    return "" if value is None else str(value).strip()


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        """Register a new regular user. Returns (success, message)."""
        sid = _strip(student_id)
        name_text = _strip(name)
        tel_text = _strip(tel) or None
        checks = (
            validator.validate_student_id(sid),
            validator.validate_name(name_text),
            validator.validate_password(password),
            validator.validate_tel(tel_text),
        )
        for ok, error in checks:
            if not ok:
                return False, error
        try:
            if self.get_user_by_id(sid) is not None:
                return False, f"Student ID '{sid}' is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, name_text, encryptor.md5_hash(password), tel_text),
            )
        except DatabaseError:
            return False, "Registration failed because of a database error. Please try again."
        log_operation("register_user", sid, f"name={name_text}")
        return True, f"Registration successful! Student ID: {sid}, Name: {name_text}."

    def get_user_by_id(self, student_id):
        sid = _strip(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query(
                f"SELECT {PUBLIC_FIELDS} FROM user WHERE StudentId = ?", (sid,)
            )
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query(
                f"SELECT {PUBLIC_FIELDS} FROM user ORDER BY StudentId"
            )
        except DatabaseError:
            return []

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update name, contact and/or password. None means 'leave unchanged'."""
        sid = _strip(student_id)
        if self.get_user_by_id(sid) is None:
            return False, f"User '{sid}' was not found."
        assignments, params = [], []
        if name is not None:
            name_text = _strip(name)
            ok, error = validator.validate_name(name_text)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(name_text)
        if tel is not None:
            tel_text = _strip(tel) or None
            ok, error = validator.validate_tel(tel_text)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(tel_text)
        if password:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", params
            )
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("update_user", _operator(), f"student_id={sid} changed={len(assignments) - 1} field(s)")
        return True, f"User '{sid}' updated successfully."

    def set_role(self, student_id, is_admin):
        sid = _strip(student_id)
        if self.get_user_by_id(sid) is None:
            return False, f"User '{sid}' was not found."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DatabaseError:
            return False, "Role change failed because of a database error."
        role = "Administrator" if is_admin else "Regular user"
        log_operation("change_role", _operator(), f"student_id={sid} role={role}")
        return True, f"Role of '{sid}' changed to {role}."

    def delete_user(self, student_id):
        """Delete a user. Refused while the user has loans or reservations."""
        sid = _strip(student_id)
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.fetch(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    raise BusinessRuleError(f"User '{sid}' was not found.")
                active = db_manager.fetch(
                    conn,
                    "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )[0]["n"]
                if active:
                    raise BusinessRuleError(
                        f"User '{sid}' has {active} active loan(s) or reservation(s). Return them first."
                    )
                db_manager.run(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                db_manager.run(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("delete_user", _operator(), f"student_id={sid}")
        return True, f"User '{sid}' has been deleted."


user_service = UserService()
