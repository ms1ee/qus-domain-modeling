"""User management: registration, lookup, profile updates, permissions and deletion."""
from models.user import User
from services.book_service import renumber_queue
from utils.database import DB_ERROR_MESSAGE, db_manager, fetch_all, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator
from services.auth_service import auth_service


def _count_admins(conn) -> int:
    return fetch_one(conn, "SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")["total"]


class UserService:
    """Business operations on user accounts."""

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        student_id = clean_text(student_id)
        name = clean_text(name)
        tel = clean_text(tel) or None
        for ok, msg in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
        ):
            if not ok:
                return False, msg
        if tel is not None:
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
        try:
            if self.get_user_by_id(student_id) is not None:
                return False, "This student ID is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (student_id, name, encryptor.md5_hash(password), tel),
            )
        except Exception as exc:
            log_error("register_user", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("register", student_id, "New regular user registered")
        return True, f"Registration successful! Welcome, {name}. Your student ID is {student_id}."

    def get_user_by_id(self, student_id):
        """Return the User with this student ID, or None."""
        student_id = clean_text(student_id)
        if not student_id:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        except Exception as exc:
            log_error("get_user_by_id", str(exc))
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self) -> list:
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except Exception as exc:
            log_error("get_all_users", str(exc))
            return []
        return [User.from_row(r) for r in rows]

    def count_users(self) -> int:
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS total FROM user")[0]["total"]
        except Exception as exc:
            log_error("count_users", str(exc))
            return 0

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update profile fields; None keeps the current value. Returns (bool, str)."""
        student_id = clean_text(student_id)
        updates, params = [], []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            updates.append("Name = ?")
            params.append(clean_text(name))
        if tel is not None:
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            updates.append("tel = ?")
            params.append(clean_text(tel))
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            updates.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not updates:
            return False, "No changes were provided."
        params.append(student_id)
        try:
            if self.get_user_by_id(student_id) is None:
                return False, "User not found."
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(updates)}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                tuple(params),
            )
        except Exception as exc:
            log_error("update_user", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("update_user", auth_service.actor_id(), f"Updated user {student_id}")
        return True, f"User {student_id} was updated successfully."

    def set_user_role(self, student_id, is_admin: bool):
        """Grant or revoke administrator privileges. Returns (bool, str)."""
        student_id = clean_text(student_id)
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(conn, "SELECT * FROM user WHERE StudentId = ?", (student_id,))
                if row is None:
                    return False, "User not found."
                if not is_admin and row["IsAdmin"] and _count_admins(conn) <= 1:
                    return False, "Cannot revoke the privileges of the last administrator."
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, student_id),
                )
        except Exception as exc:
            log_error("set_user_role", str(exc))
            return False, DB_ERROR_MESSAGE
        role = "Administrator" if is_admin else "Regular User"
        log_operation("set_role", auth_service.actor_id(), f"User {student_id} role set to {role}")
        return True, f"User {student_id} is now a {role}."

    def delete_user(self, student_id):
        """Delete a user. Refuses when the user has active loans. Returns (bool, str)."""
        student_id = clean_text(student_id)
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(conn, "SELECT * FROM user WHERE StudentId = ?", (student_id,))
                if row is None:
                    return False, "User not found."
                if row["IsAdmin"] and _count_admins(conn) <= 1:
                    return False, "Cannot delete the last administrator account."
                active = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (student_id,),
                )["total"]
                if active:
                    return False, f"User still has {active} active loan(s). Books must be returned first."
                queued = fetch_all(
                    conn,
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0 AND BorrowState = 0",
                    (student_id,),
                )
                for item in queued:
                    conn.execute(
                        "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?",
                        (item["BookId"],),
                    )
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
                for item in queued:
                    renumber_queue(conn, item["BookId"])
        except Exception as exc:
            log_error("delete_user", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("delete_user", auth_service.actor_id(), f"Deleted user {student_id}")
        return True, f"User {student_id} and their circulation history were deleted."


user_service = UserService()
