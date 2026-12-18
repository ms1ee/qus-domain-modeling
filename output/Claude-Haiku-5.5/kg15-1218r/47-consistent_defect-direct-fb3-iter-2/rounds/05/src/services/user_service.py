"""User account management service."""

from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import get_current_actor, log_operation
from utils.validators import validate_contact, validate_name, validate_password, validate_student_id

PUBLIC_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _clean_optional(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class UserService:
    """CRUD and permission operations on user accounts."""

    def get_user_credentials(self, student_id):
        """Return the full user row including the password hash, or None. For authentication only."""
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", ((student_id or "").strip(),))
        return rows[0] if rows else None

    def get_user_by_id(self, student_id):
        rows = db_manager.execute_query(
            f"SELECT {PUBLIC_COLUMNS} FROM user WHERE StudentId = ?", ((student_id or "").strip(),)
        )
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(f"SELECT {PUBLIC_COLUMNS} FROM user ORDER BY StudentId")

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        sid = _clean_optional(student_id) or ""
        uname = _clean_optional(name) or ""
        contact = _clean_optional(tel)
        checks = [
            validate_student_id(sid),
            validate_name(uname),
            validate_password(password),
            validate_contact(contact),
        ]
        for valid, error in checks:
            if not valid:
                return False, error
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone():
                    raise BusinessRuleError("This student ID is already registered.")
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, uname, encryptor.md5_hash(password), contact),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Registration failed due to a database error."
        log_operation("REGISTER", get_current_actor(), f"New user registered: {sid}")
        return True, f"Registration successful! Welcome, {uname}. Your student ID is {sid}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None means 'leave unchanged'. Returns (success, message)."""
        sid = _clean_optional(student_id) or ""
        updates = {}
        if name is not None:
            valid, error = validate_name(name)
            if not valid:
                return False, error
            updates["Name"] = str(name).strip()
        if password is not None:
            valid, error = validate_password(password)
            if not valid:
                return False, error
            updates["Password"] = encryptor.md5_hash(password)
        if tel is not None:
            valid, error = validate_contact(tel)
            if not valid:
                return False, error
            updates["tel"] = _clean_optional(tel)
        if not updates:
            return False, "No changes were provided."
        try:
            if self.get_user_credentials(sid) is None:
                return False, "User not found."
            assignments = ", ".join(f"{column} = ?" for column in updates)
            db_manager.execute_update(
                f"UPDATE user SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (*updates.values(), sid),
            )
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("UPDATE_USER", get_current_actor(), f"User {sid} updated: {', '.join(updates)}")
        return True, f"User {sid} updated successfully."

    def set_permission(self, student_id, is_admin):
        """Change a user's privilege level. Returns (success, message)."""
        sid = _clean_optional(student_id) or ""
        try:
            if self.get_user_credentials(sid) is None:
                return False, "User not found."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DatabaseError:
            return False, "Permission update failed due to a database error."
        role = "an administrator" if is_admin else "a regular user"
        log_operation("SET_PERMISSION", get_current_actor(), f"User {sid} set to {role}")
        return True, f"Permission updated: {sid} is now {role}."

    def delete_user(self, student_id):
        """Delete a user with no active loans or reservations. Returns (success, message)."""
        sid = _clean_optional(student_id) or ""
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise BusinessRuleError("User not found.")
                active = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR (BookingState > 0 AND ReturnTime IS NULL))",
                    (sid,),
                ).fetchone()["total"]
                if active:
                    raise BusinessRuleError(
                        "This user still has active loans or reservations. Return books and cancel reservations first."
                    )
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("DELETE_USER", get_current_actor(), f"User {sid} deleted")
        return True, f"User {sid} has been deleted."


user_service = UserService()
