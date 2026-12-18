"""User account management: registration, CRUD and privilege settings."""

from models.user import User
from utils.database import db_manager, db_safe, fetch_rows, renumber_reservation_queue
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def current_actor():
    """Return the student ID of the logged-in user, used for operation logs."""
    try:
        from services.auth_service import auth_service
    except ImportError:
        return "system"
    user = auth_service.current_user
    return user.student_id if user is not None else "anonymous"


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    """Service methods do not check permissions; menus check administrator rights before calling."""

    @db_safe(default=(False, DB_ERROR_MESSAGE))
    def register_user(self, student_id, name, password, tel=None):
        ok, message = self.create_user(student_id, name, password, tel=tel, is_admin=0)
        if not ok:
            return False, message
        return True, (f"Registration successful! Welcome, {_clean(name)}. "
                      f"Your student ID is {_clean(student_id)}.")

    @db_safe(default=(False, DB_ERROR_MESSAGE))
    def create_user(self, student_id, name, password, tel=None, is_admin=0):
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_name(name)
        if not ok:
            return False, error
        ok, error = validator.validate_password(password)
        if not ok:
            return False, error
        tel_text = _clean(tel) or None
        if tel_text:
            ok, error = validator.validate_contact(tel_text)
            if not ok:
                return False, error
        if int(is_admin) not in (0, 1):
            return False, "Administrator flag must be 0 or 1."

        sid = _clean(student_id)
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' already exists."
        db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
            (sid, _clean(name), encryptor.md5_hash(password), int(is_admin), tel_text))
        log_operation("USER_CREATE", current_actor(),
                      f"created user {sid} (administrator={int(is_admin)})")
        return True, f"User '{sid}' created successfully."

    @db_safe(default=None)
    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    @db_safe(default=list)
    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    @db_safe(default=(False, DB_ERROR_MESSAGE))
    def update_user(self, student_id, name=None, password=None, tel=None):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        assignments, params, changed = [], [], []
        if name is not None:
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(_clean(name))
            changed.append("name")
        if password is not None and password != "":
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if tel is not None:
            tel_text = _clean(tel)
            if tel_text:
                ok, error = validator.validate_contact(tel_text)
                if not ok:
                    return False, error
            assignments.append("tel = ?")
            params.append(tel_text or None)
            changed.append("contact")
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(user.student_id)
        db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", params)
        log_operation("USER_UPDATE", current_actor(),
                      f"updated user {user.student_id}: {', '.join(changed)}")
        return True, "User information updated successfully."

    @db_safe(default=(False, DB_ERROR_MESSAGE))
    def delete_user(self, student_id):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        sid = user.student_id
        with db_manager.transaction() as conn:
            active = fetch_rows(conn, "SELECT COUNT(*) AS c FROM user_book "
                                      "WHERE StudentId = ? AND BorrowState = 1", (sid,))[0]["c"]
            if active:
                return False, f"Cannot delete: the user still has {active} borrowed book(s)."
            pending = fetch_rows(conn, "SELECT BookKey, BookId FROM user_book WHERE StudentId = ? "
                                       "AND BorrowState = 0 AND BookingState > 0", (sid,))
            for row in pending:
                conn.execute("UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) "
                             "WHERE BookKey = ?", (row["BookKey"],))
            conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
            conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
            for book_id in {row["BookId"] for row in pending}:
                renumber_reservation_queue(conn, book_id)
        log_operation("USER_DELETE", current_actor(), f"deleted user {sid}")
        return True, f"User '{sid}' deleted successfully."

    @db_safe(default=0)
    def count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return int(rows[0]["c"]) if rows else 0

    @db_safe(default=(False, DB_ERROR_MESSAGE))
    def set_admin_role(self, student_id, is_admin):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if user.admin == bool(target):
            return False, f"User '{user.student_id}' already has that privilege level."
        if target == 0 and self.count_admins() <= 1:
            return False, "At least one administrator must remain in the system."
        db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (target, user.student_id))
        role = "administrator" if target else "regular user"
        log_operation("USER_PRIVILEGE", current_actor(),
                      f"set user {user.student_id} to {role}")
        return True, f"User '{user.student_id}' is now a {role}."


user_service = UserService()
