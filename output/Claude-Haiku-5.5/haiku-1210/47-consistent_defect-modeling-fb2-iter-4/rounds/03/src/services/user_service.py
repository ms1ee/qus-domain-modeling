"""User account management."""
from models.entities import User
from services.common import DB_ERROR_MSG, clean, current_actor
from utils.database import DatabaseError, ServiceError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class UserService:
    """CRUD operations and role management for user accounts."""

    def register_user(self, student_id, name, password, tel=None):
        sid = clean(student_id)
        nm = clean(name)
        tel_value = clean(tel) or None
        checks = (
            validator.validate_student_id(sid),
            validator.validate_name(nm),
            validator.validate_password(password),
            validator.validate_tel(tel_value),
        )
        for ok, msg in checks:
            if not ok:
                return False, msg
        try:
            if self.get_user_by_id(sid) is not None:
                return False, "This student ID is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, nm, encryptor.md5_hash(password), tel_value),
            )
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("USER_REGISTER", sid, f"registered user '{nm}'")
        return True, f"Registration successful. Welcome, {nm}! Your account has been created."

    def get_user_by_id(self, student_id):
        sid = clean(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self) -> list[User]:
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def count_admins(self) -> int:
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")
        except DatabaseError:
            return 0
        return int(rows[0]["total"]) if rows else 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update the given fields; None means 'unchanged'. Empty password is ignored."""
        sid = clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            value = clean(name)
            ok, msg = validator.validate_name(value)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(value)
        if password:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            value = clean(tel)
            ok, msg = validator.validate_tel(value)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(value or None)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                tuple(params + [sid]),
            )
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("USER_UPDATE", current_actor(), f"updated user {sid}")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges."""
        sid = clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if not is_admin and user.is_administrator and self.count_admins() <= 1:
            return False, "Cannot demote the last administrator."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DatabaseError:
            return False, DB_ERROR_MSG
        role = "administrator" if is_admin else "regular user"
        log_operation("USER_ROLE", current_actor(), f"set {sid} role to {role}")
        return True, f"User {sid} is now a {role}."

    def delete_user(self, student_id):
        """Delete a user. Users with active loans cannot be deleted."""
        sid = clean(student_id)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    raise ServiceError("User not found.")
                active = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()[0]
                if active:
                    raise ServiceError(
                        f"This user still has {active} active loan(s). Return the books first."
                    )
                if row["IsAdmin"] and conn.execute(
                    "SELECT COUNT(*) FROM user WHERE IsAdmin = 1"
                ).fetchone()[0] <= 1:
                    raise ServiceError("Cannot delete the last administrator.")
                # Release any reservation queue positions held by this user.
                while True:
                    res = conn.execute(
                        "SELECT RecordId, BookId, BookingState FROM user_book "
                        "WHERE StudentId = ? AND BookingState > 0 LIMIT 1",
                        (sid,),
                    ).fetchone()
                    if res is None:
                        break
                    conn.execute("DELETE FROM user_book WHERE RecordId = ?", (res["RecordId"],))
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BookingState > ?",
                        (res["BookId"], res["BookingState"]),
                    )
                    conn.execute(
                        "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?",
                        (res["BookId"],),
                    )
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except ServiceError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("USER_DELETE", current_actor(), f"deleted user {sid}")
        return True, f"User {sid} deleted successfully."


user_service = UserService()
