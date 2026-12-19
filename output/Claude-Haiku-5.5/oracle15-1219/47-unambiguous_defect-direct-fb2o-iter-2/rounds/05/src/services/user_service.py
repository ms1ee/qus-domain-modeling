"""User account management service."""
from services.common import optional, renumber_queue, run_transaction, text
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class UserService:
    def get_user_by_id(self, student_id):
        sid = text(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        sid = text(student_id)
        ok, msg = validator.validate_name(name)
        if not ok:
            return False, msg
        name_value = text(name)
        ok, msg = validator.validate_password(password)
        if not ok:
            return False, msg
        ok, msg = validator.validate_tel(tel)
        if not ok:
            return False, msg
        contact = optional(tel)
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, name_value, encryptor.md5_hash(password), contact),
            )
        except DatabaseError:
            return False, "Registration failed due to a database error."
        log_operation("register", sid, "regular user registered")
        return True, f"Registration successful! Welcome, {name_value}. Your student ID is {sid}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update selected fields of a user. None means keep the current value."""
        sid = text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(text(name))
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
            params.append(optional(tel))
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params))
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("update_user", sid, "user information updated")
        return True, f"User '{sid}' updated successfully."

    def set_admin_flag(self, student_id, is_admin):
        """Change a user's privilege level. Returns (bool success, str message)."""
        sid = text(student_id)

        def _set(conn, sid, is_admin):
            user = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
            if user is None:
                return False, "User not found."
            if not is_admin and user["IsAdmin"]:
                admins = conn.execute("SELECT COUNT(*) FROM user WHERE IsAdmin = 1").fetchone()[0]
                if admins <= 1:
                    return False, "Cannot demote the last administrator."
            conn.execute(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
            return True, f"User '{sid}' is now {'an administrator' if is_admin else 'a regular user'}."

        ok, msg = run_transaction("set_admin_flag", _set, sid, bool(is_admin))
        if ok:
            log_operation("change_role", sid, f"is_admin={bool(is_admin)}")
        return ok, msg

    def delete_user(self, student_id):
        """Delete a user and their circulation history. Users with unreturned books cannot be deleted."""
        sid = text(student_id)

        def _delete(conn, sid):
            user = conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)).fetchone()
            if user is None:
                return False, "User not found."
            active = conn.execute(
                "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
            ).fetchone()[0]
            if active:
                return False, f"User still has {active} unreturned book(s); they must return them first."
            reserved_books = [
                r["BookId"]
                for r in conn.execute(
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0", (sid,)
                ).fetchall()
            ]
            conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
            conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
            for book_id in set(reserved_books):
                renumber_queue(conn, book_id)
            return True, f"User '{sid}' deleted."

        ok, msg = run_transaction("delete_user", _delete, sid)
        if ok:
            log_operation("delete_user", sid, "user deleted")
        return ok, msg


user_service = UserService()
