"""User account management."""
from models.user import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

USER_COLUMNS = "StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime"


def _clean_optional(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _actor():
    from services.auth_service import current_actor  # lazy import avoids a cycle
    return current_actor()


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        """Create a regular user account. Returns (success, message)."""
        checks = [
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ]
        for ok, error in checks:
            if not ok:
                return False, error
        sid = str(student_id).strip()
        clean_name = str(name).strip()
        contact = _clean_optional(tel)
        try:
            if self.get_user_by_id(sid) is not None:
                return False, f"Student ID '{sid}' already exists. Please choose another one."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, clean_name, encryptor.md5_hash(password), contact),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("REGISTER", sid, "regular user account created")
        return True, f"Registration successful! Welcome, {clean_name}. Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        """Return a User or None."""
        sid = _clean_optional(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
        return int(rows[0]["cnt"]) if rows else 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update selected fields. None means unchanged; tel '' clears the contact."""
        sid = _clean_optional(student_id)
        if not sid:
            return False, "Student ID cannot be empty."
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if password is not None:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, error = validator.validate_tel(tel)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(_clean_optional(tel))
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("UPDATE_USER", _actor(), f"updated user {sid}")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant (True) or revoke (False) administrator rights."""
        sid = _clean_optional(student_id)
        user = self.get_user_by_id(sid) if sid else None
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if user.is_admin == target:
            return True, f"No change: {user.name} already has this role."
        try:
            if target == 0 and self.count_admins() <= 1:
                return False, "Cannot remove administrator rights from the last administrator."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (target, sid))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("SET_ROLE", _actor(), f"user={sid} admin={target}")
        role = "an administrator" if target else "a regular user"
        return True, f"{user.name} is now {role}."

    def delete_user(self, student_id):
        """Delete a user and their circulation history (refused while loans/reservations are active)."""
        sid = _clean_optional(student_id)
        user = self.get_user_by_id(sid) if sid else None
        if user is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                active = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)", (sid,)).fetchone()["cnt"]
                if active:
                    return False, (f"Cannot delete user: {active} active loan(s) or reservation(s) "
                                   "must be closed first.")
                if user.is_admin == 1:
                    admins = conn.execute("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1").fetchone()["cnt"]
                    if admins <= 1:
                        return False, "Cannot delete the last administrator account."
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("DELETE_USER", _actor(), f"deleted user {sid}")
        return True, f"User '{sid}' has been deleted."


user_service = UserService()
