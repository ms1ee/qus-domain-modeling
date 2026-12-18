"""User account management service."""
from models.user import User
from utils.database import DB_ERROR_MESSAGE, db_manager, fetch_all, guarded, renumber_queue
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


class UserService:
    """CRUD operations on user accounts."""

    @guarded(lambda: None)
    def get_user_by_id(self, student_id):
        key = _clean(student_id)
        if key is None:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (key,))
        return User.from_row(rows[0]) if rows else None

    @guarded(lambda: [])
    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    @guarded(lambda: (False, DB_ERROR_MESSAGE))
    def register_user(self, student_id, name, password, tel=None):
        student_id = _clean(student_id) or ""
        name = _clean(name) or ""
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_name(name)
        if not ok:
            return False, error
        ok, error = validator.validate_password(password)
        if not ok:
            return False, error
        ok, error = validator.validate_tel(tel)
        if not ok:
            return False, error
        tel = _clean(tel)
        if self.get_user_by_id(student_id) is not None:
            return False, f"Student ID '{student_id}' is already registered."
        db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (student_id, name, encryptor.md5_hash(password), tel),
        )
        log_operation("register", student_id, "New regular user registered")
        return True, f"Registration successful! Welcome, {name} (Student ID: {student_id})."

    @guarded(lambda: (False, DB_ERROR_MESSAGE))
    def update_user(self, student_id, name=None, password=None, tel=None):
        key = _clean(student_id)
        if key is None:
            return False, "Student ID cannot be empty."
        if self.get_user_by_id(key) is None:
            return False, "User not found."
        assignments, params = [], []
        if _clean(name):
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(_clean(name))
        if password not in (None, ""):
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if _clean(tel):
            ok, error = validator.validate_tel(tel)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(_clean(tel))
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
            tuple(params) + (key,),
        )
        log_operation("update_user", key, "User information updated")
        return True, "User information updated successfully."

    @guarded(lambda: (False, DB_ERROR_MESSAGE))
    def set_user_permission(self, student_id, is_admin):
        key = _clean(student_id)
        user = self.get_user_by_id(key) if key else None
        if user is None:
            return False, "User not found."
        if not is_admin and user.is_admin:
            admins = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]
            if admins <= 1:
                return False, "Cannot demote the last administrator."
        if user.is_admin == bool(is_admin):
            return True, f"User {key} already has this role."
        db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (1 if is_admin else 0, key),
        )
        log_operation("set_permission", key, f"Role set to {'Administrator' if is_admin else 'Regular User'}")
        return True, f"User {key} is now {'an administrator' if is_admin else 'a regular user'}."

    @guarded(lambda: (False, DB_ERROR_MESSAGE))
    def delete_user(self, student_id):
        key = _clean(student_id)
        if key is None:
            return False, "Student ID cannot be empty."
        with db_manager.transaction() as conn:
            rows = fetch_all(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (key,))
            if not rows:
                return False, "User not found."
            if rows[0]["IsAdmin"]:
                admins = fetch_all(conn, "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]
                if admins <= 1:
                    return False, "Cannot delete the last administrator."
            active = fetch_all(
                conn,
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                (key,),
            )[0]["c"]
            if active:
                return False, (f"Cannot delete user {key}: {active} book(s) are still on loan. "
                               "Return them first.")
            affected = [row["BookId"] for row in fetch_all(
                conn,
                "SELECT DISTINCT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0",
                (key,),
            )]
            conn.execute("DELETE FROM user_book WHERE StudentId = ?", (key,))
            conn.execute("DELETE FROM user WHERE StudentId = ?", (key,))
            for book_id in affected:
                renumber_queue(conn, book_id)
        log_operation("delete_user", key, "User account deleted")
        return True, f"User {key} has been deleted."


user_service = UserService()
