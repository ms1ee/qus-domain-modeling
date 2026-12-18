"""User account management."""
from services.auth_service import auth_service
from services.book_service import sync_reservations
from utils.database import BusinessError, DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text, validator

USER_COLUMNS = "StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime"


def _exists(conn, student_id):
    return conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (student_id,)).fetchone() is not None


class UserService:
    """Registration and administration of user accounts."""

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        sid = clean_text(student_id)
        uname = clean_text(name)
        contact = clean_text(tel)
        checks = [
            validator.validate_student_id(sid),
            validator.validate_name(uname),
            validator.validate_password(password),
            validator.validate_tel(contact),
        ]
        for ok, error in checks:
            if not ok:
                return False, error
        try:
            with db_manager.transaction() as conn:
                if _exists(conn, sid):
                    raise BusinessError("This student ID is already registered.")
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, uname, encryptor.md5_hash(password), contact or None),
                )
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("register_user", sid, f"Registered user '{uname}'")
        return True, f"Registration successful! Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        """Return the user dict (including the MD5 password hash) or None."""
        try:
            rows = db_manager.execute_query(
                f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?",
                (clean_text(student_id),),
            )
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update the given fields (None keeps the current value). Returns (success, message)."""
        sid = clean_text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            value = clean_text(name)
            ok, error = validator.validate_name(value)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(value)
        if password is not None:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            value = clean_text(tel)
            ok, error = validator.validate_tel(value)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(value or None)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("update_user", auth_service.actor_id(), f"Updated user {sid}")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges. Returns (success, message)."""
        sid = clean_text(student_id)
        try:
            with db_manager.transaction() as conn:
                if not _exists(conn, sid):
                    raise BusinessError("User not found.")
                if not is_admin:
                    admins = conn.execute("SELECT COUNT(*) FROM user WHERE IsAdmin = 1").fetchone()[0]
                    current = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                    if current["IsAdmin"] and admins <= 1:
                        raise BusinessError("Cannot demote the last administrator.")
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, sid),
                )
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        role = "administrator" if is_admin else "regular user"
        log_operation("set_user_role", auth_service.actor_id(), f"User {sid} is now {role}")
        return True, f"User {sid} is now a {role}."

    def delete_user(self, student_id):
        """Delete a user and their circulation records. Returns (success, message)."""
        sid = clean_text(student_id)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    raise BusinessError("User not found.")
                active = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()[0]
                if active:
                    raise BusinessError(f"User still has {active} unreturned book(s); they must be returned first.")
                if row["IsAdmin"]:
                    admins = conn.execute("SELECT COUNT(*) FROM user WHERE IsAdmin = 1").fetchone()[0]
                    if admins <= 1:
                        raise BusinessError("Cannot delete the last administrator.")
                reserved = [
                    r["BookId"] for r in conn.execute(
                        "SELECT DISTINCT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0",
                        (sid,),
                    ).fetchall()
                ]
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
                for book_id in reserved:
                    sync_reservations(conn, book_id)
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("delete_user", auth_service.actor_id(), f"Deleted user {sid}")
        return True, f"User {sid} deleted."


user_service = UserService()
