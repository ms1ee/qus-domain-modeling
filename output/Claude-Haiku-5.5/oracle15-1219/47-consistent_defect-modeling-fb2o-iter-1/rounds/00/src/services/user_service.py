"""User account management service."""
from models.entities import User
from utils.database import db_manager, db_safe
from utils.encrypt import encryptor
from utils.logger import get_current_operator, log_operation
from utils.validators import validator


class UserService:
    """Registration, lookup, update, deletion and role management of users."""

    @db_safe(kind="msg")
    def register_user(self, student_id, name, password, tel=None):
        """Self-service registration of a regular user."""
        return self._create_user(student_id, name, password, tel, 0, "REGISTER")

    @db_safe(kind="msg")
    def admin_create_user(self, student_id, name, password, tel=None, is_admin=0):
        """Administrator-initiated account creation (role may be set)."""
        return self._create_user(student_id, name, password, tel,
                                 1 if is_admin else 0, "USER_CREATE")

    def _create_user(self, student_id, name, password, tel, is_admin, action):
        sid = (student_id or "").strip()
        name = (name or "").strip()
        tel = (tel or "").strip()
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_name(name)
        if not ok:
            return False, err
        ok, err = validator.validate_password(password)
        if not ok:
            return False, err
        ok, err = validator.validate_tel(tel)
        if not ok:
            return False, err
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."
        db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
            (sid, name, encryptor.md5_hash(password), is_admin, tel or None))
        log_operation(action, sid if action == "REGISTER" else get_current_operator(),
                      f"created user {sid} (admin={is_admin})")
        return True, f"Registration successful! Student ID: {sid}, Name: {name}."

    @db_safe(kind="none")
    def get_user_by_id(self, student_id):
        """Return the User with the given student ID, or None."""
        sid = (student_id or "").strip()
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    @db_safe(kind="list")
    def get_all_users(self):
        """Return all users ordered by student ID."""
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(r) for r in rows]

    @db_safe(kind="none")
    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")
        return int(rows[0]["c"]) if rows else 0

    @db_safe(kind="none")
    def count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return int(rows[0]["c"]) if rows else 0

    @db_safe(kind="msg")
    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update selected fields. None means unchanged; tel "" clears the contact."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            name = name.strip()
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            assignments.append("Name = ?")
            params.append(name)
        if password:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            tel = tel.strip()
            ok, err = validator.validate_tel(tel)
            if not ok:
                return False, err
            assignments.append("tel = ?")
            params.append(tel or None)
        if not assignments:
            return False, "No changes were made."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(user.student_id)
        db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params))
        log_operation("USER_UPDATE", get_current_operator(),
                      f"updated user {user.student_id}")
        return True, "User information updated successfully."

    @db_safe(kind="msg")
    def delete_user(self, student_id):
        """Delete a user who has no active loans or reservations."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        active = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
            "AND (BorrowState = 1 OR BookingState > 0)", (user.student_id,))[0]["c"]
        if active:
            return False, (f"Cannot delete: user has {active} active loan(s) or reservation(s). "
                           "Return books and cancel reservations first.")
        if user.is_administrator and (self.count_admins() or 0) <= 1:
            return False, "Cannot delete the last administrator account."
        with db_manager.transaction() as conn:
            conn.execute("DELETE FROM user_book WHERE StudentId = ?", (user.student_id,))
            conn.execute("DELETE FROM user WHERE StudentId = ?", (user.student_id,))
        log_operation("USER_DELETE", get_current_operator(), f"deleted user {user.student_id}")
        return True, f"User '{user.student_id}' has been deleted."

    @db_safe(kind="msg")
    def set_user_role(self, student_id, is_admin):
        """Change a user's privilege level (True/1 = administrator)."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        new_value = 1 if is_admin else 0
        if user.is_administrator and not new_value and (self.count_admins() or 0) <= 1:
            return False, "Cannot demote the last administrator account."
        if user.is_admin == new_value:
            return False, f"User already has the role: {user.role_name}."
        db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (new_value, user.student_id))
        role = "Administrator" if new_value else "Regular User"
        log_operation("ROLE_CHANGE", get_current_operator(),
                      f"user {user.student_id} set to {role}")
        return True, f"User '{user.student_id}' is now a {role}."


user_service = UserService()
