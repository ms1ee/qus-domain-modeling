"""User account management (CRUD, privilege levels)."""
from services.auth_service import auth_service
from services.reservation_queue import remove_all_reservations_for_user
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text, validator

USER_FIELDS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


class UserService:
    """Business operations on user accounts. Permission checks happen in the menus."""

    def register_user(self, student_id, name, password, tel=None):
        """Create a regular user account. Returns (success, message)."""
        for ok, msg in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ):
            if not ok:
                return False, msg
        sid = clean_text(student_id)
        name = clean_text(name)
        tel = clean_text(tel)
        try:
            if self.get_user_by_id(sid) is not None:
                return False, "This student ID is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, name, encryptor.md5_hash(password), tel),
            )
        except DatabaseError:
            return False, "Registration failed because of a database error."
        log_operation("register_user", sid, "regular user account created")
        return True, f"Registration successful. Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        """Return the user record (without password) or None."""
        sid = clean_text(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query(f"SELECT {USER_FIELDS} FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        """Return all user records ordered by student ID."""
        try:
            return db_manager.execute_query(f"SELECT {USER_FIELDS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None means 'leave unchanged'; '' clears contact."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User does not exist."
        assignments, params = [], []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(clean_text(name))
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(clean_text(tel))
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(user["StudentId"])
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
            )
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("update_user", auth_service.current_student_id() or "system", f"target={user['StudentId']}")
        return True, f"User {user['StudentId']} updated successfully."

    def set_admin_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges. Returns (success, message)."""
        sid = clean_text(student_id)
        if not sid:
            return False, "Student ID is required."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    return False, "User does not exist."
                if not is_admin and row[0] == 1 and self._admin_count(conn) <= 1:
                    return False, "Cannot remove the last administrator."
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, sid),
                )
        except DatabaseError:
            return False, "Role change failed because of a database error."
        log_operation("set_role", auth_service.current_student_id() or "system",
                      f"target={sid} admin={bool(is_admin)}")
        return True, f"User {sid} is now {'an administrator' if is_admin else 'a regular user'}."

    def delete_user(self, student_id):
        """Delete a user with no active loans, along with their history and reservations."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User does not exist."
        sid = user["StudentId"]
        try:
            with db_manager.transaction() as conn:
                active = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()[0]
                if active:
                    return False, f"User still has {active} unreturned book(s). Returns are required first."
                if user["IsAdmin"] == 1 and self._admin_count(conn) <= 1:
                    return False, "Cannot delete the last administrator."
                remove_all_reservations_for_user(conn, sid)
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("delete_user", auth_service.current_student_id() or "system", f"target={sid}")
        return True, f"User {sid} deleted."

    @staticmethod
    def _admin_count(conn):
        return conn.execute("SELECT COUNT(*) FROM user WHERE IsAdmin = 1").fetchone()[0]


user_service = UserService()
