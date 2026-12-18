"""User account management service (CRUD, roles and passwords)."""
from models.entities import User
from utils.database import db_failure, db_manager, guarded
from utils.encrypt import encryptor
from utils.logger import current_actor, log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    """Creates, reads, updates and deletes user accounts."""

    def __init__(self):
        self._db = db_manager

    @staticmethod
    def _validate(student_id, name, password, tel):
        checks = (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        )
        for ok, msg in checks:
            if not ok:
                return False, msg
        return True, ""

    @guarded(db_failure)
    def create_user(self, student_id, name, password, tel=None, is_admin=False):
        """Create an account (used by registration and by administrators)."""
        student_id = _clean(student_id)
        name = _clean(name)
        tel = _clean(tel) or None
        ok, msg = self._validate(student_id, name, password, tel)
        if not ok:
            return False, msg
        if self.get_user_by_id(student_id) is not None:
            return False, f"Student ID '{student_id}' already exists."
        self._db.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
            (student_id, name, encryptor.md5_hash(password), 1 if is_admin else 0, tel),
        )
        log_operation("USER_CREATE", current_actor(),
                      f"student_id={student_id}, admin={1 if is_admin else 0}")
        return True, f"User '{name}' registered successfully (Student ID: {student_id})."

    def register_user(self, student_id, name, password, tel=None):
        """Self-registration: always creates a regular user."""
        return self.create_user(student_id, name, password, tel=tel, is_admin=False)

    @guarded(lambda: None)
    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        rows = self._db.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    @guarded(list)
    def get_all_users(self):
        rows = self._db.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    @guarded(list)
    def count_admins(self):
        return self._db.execute_scalar("SELECT COUNT(*) FROM user WHERE IsAdmin = 1")

    @guarded(db_failure)
    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update fields. None or '' keeps name/password; tel='' clears the contact."""
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        assignments = []
        params = []
        if _clean(name):
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(_clean(name))
        if password:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            cleaned = _clean(tel)
            if cleaned:
                ok, msg = validator.validate_tel(cleaned)
                if not ok:
                    return False, msg
                assignments.append("tel = ?")
                params.append(cleaned)
            else:
                assignments.append("tel = ?")
                params.append(None)
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        self._db.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
        )
        log_operation("USER_UPDATE", current_actor(), f"student_id={sid}")
        return True, f"User '{sid}' updated successfully."

    @guarded(db_failure)
    def set_user_role(self, student_id, is_admin):
        """Grant (True) or revoke (False) administrator rights."""
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if not is_admin and user.is_admin == 1 and self.count_admins() <= 1:
            return False, "At least one administrator must remain in the system."
        new_value = 1 if is_admin else 0
        if user.is_admin == new_value:
            return True, f"User '{sid}' already has this role ({user.role_name})."
        self._db.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (new_value, sid),
        )
        log_operation("USER_ROLE", current_actor(), f"student_id={sid}, admin={new_value}")
        role = "Administrator" if is_admin else "Regular User"
        return True, f"User '{sid}' permission level changed to {role}."

    @guarded(db_failure)
    def delete_user(self, student_id):
        """Delete an account. Refused while the user has loans or reservations."""
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if user.is_admin == 1 and self.count_admins() <= 1:
            return False, "The last administrator cannot be deleted."
        active = self._db.execute_scalar(
            "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
            (sid,),
        )
        if active:
            return False, f"User '{sid}' still has {active} active loan(s) or reservation(s)."
        with self._db.transaction() as conn:
            conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
            conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        log_operation("USER_DELETE", current_actor(), f"student_id={sid}")
        return True, f"User '{sid}' and their circulation history were deleted."


user_service = UserService()
