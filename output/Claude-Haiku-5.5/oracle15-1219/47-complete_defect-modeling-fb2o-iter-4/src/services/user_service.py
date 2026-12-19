"""User management service: registration, lookup, update, role and deletion."""
from models.entities import User
from services.borrow_service import remove_reservation_in_conn
from utils.database import db_manager, exec_stmt, fetch_rows
from utils.encrypt import encryptor
from utils.errors import BusinessError, DatabaseError
from utils.logger import log_error, log_operation
from utils.validators import validator


def _count(conn, sql, params=()):
    rows = fetch_rows(conn, sql, params)
    return int(rows[0]["cnt"] or 0) if rows else 0


def _delete_user_op(conn, student_id):
    rows = fetch_rows(conn, "SELECT * FROM user WHERE StudentId = ?", (student_id,))
    if not rows:
        raise BusinessError("User not found.")
    if _count(conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,)):
        raise BusinessError("This user still has unreturned books and cannot be deleted.")
    if int(rows[0]["IsAdmin"] or 0) == 1 and _count(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1") <= 1:
        raise BusinessError("Cannot delete the last administrator account.")
    reservations = fetch_rows(
        conn,
        "SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0",
        (student_id,),
    )
    for item in reservations:
        remove_reservation_in_conn(conn, student_id, item["BookId"])
    exec_stmt(conn, "DELETE FROM user_book WHERE StudentId = ?", (student_id,))
    exec_stmt(conn, "DELETE FROM user WHERE StudentId = ?", (student_id,))


class UserService:
    """Business operations for user accounts."""

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        for ok, message in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ):
            if not ok:
                return False, message
        sid = str(student_id).strip()
        nm = str(name).strip()
        tel_value = str(tel).strip() if tel else None
        if not tel_value:
            tel_value = None
        try:
            if self.get_user_by_id(sid) is not None:
                return False, "This student ID is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, nm, encryptor.md5_hash(password), tel_value),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("register", sid, "regular user registered")
        return True, f"Registration successful! Welcome, {nm}. Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        """Return a User or None."""
        if student_id is None:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (str(student_id).strip(),))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        """Return all users ordered by student ID."""
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update the provided fields only (None means unchanged). Returns (bool, message)."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(str(tel).strip() or None)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(user.studentId)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                params,
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("update_user", user.studentId, "user information updated")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges. Returns (bool, message)."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if int(user.isAdmin or 0) == target:
            return True, "The user already has this privilege level."
        try:
            if target == 0:
                admins = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
                if admins and int(admins[0]["cnt"] or 0) <= 1:
                    return False, "Cannot remove administrator rights from the last administrator."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (target, user.studentId),
            )
        except DatabaseError as exc:
            return False, str(exc)
        role = "administrator" if target else "regular user"
        log_operation("set_role", user.studentId, f"role changed to {role}")
        return True, f"Privilege level updated: {user.studentId} is now a {role}."

    def delete_user(self, student_id):
        """Delete a user and their circulation history. Returns (bool, message)."""
        if not student_id or not str(student_id).strip():
            return False, "Student ID cannot be empty."
        sid = str(student_id).strip()
        try:
            db_manager.run_in_transaction(_delete_user_op, sid)
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        except Exception as exc:
            log_error("delete_user", repr(exc))
            return False, "The user could not be deleted due to an unexpected error."
        log_operation("delete_user", sid, "user deleted")
        return True, f"User {sid} has been deleted."


user_service = UserService()
