"""User account management: registration, lookup, update, role and deletion."""

from services.auth_service import auth_service
from utils.database import BusinessRuleError, DatabaseError, db_manager, fetch_all
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

# Full user row as stored (Password holds the 32-character MD5 hash).
PUBLIC_COLUMNS = "StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime"
DB_FAILURE_MESSAGE = "The operation failed because of a database error. Please try again later."


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


class UserService:
    """Operations on the ``user`` table. Passwords are stored as MD5 hashes."""

    def register_user(self, student_id, name, password, tel=None):
        student_id = _clean(student_id)
        name = _clean(name)
        tel = _clean(tel) or None
        checks = (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        )
        for valid, message in checks:
            if not valid:
                return False, message
        try:
            with db_manager.transaction() as conn:
                if fetch_all(conn, "SELECT 1 FROM user WHERE StudentId = ?", (student_id,)):
                    raise BusinessRuleError(f"Student ID '{student_id}' is already registered.")
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (student_id, name, encryptor.md5_hash(password), tel),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_FAILURE_MESSAGE
        log_operation("register", auth_service.operator_id(), f"account {student_id} created")
        return True, f"Registration successful! Your student ID is {student_id}."

    def get_user_by_id(self, student_id):
        """Return the stored user record (including the MD5 password hash) or None."""
        try:
            rows = db_manager.execute_query(
                f"SELECT {PUBLIC_COLUMNS} FROM user WHERE StudentId = ?", (_clean(student_id),))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self) -> list:
        """Return all stored user records (including the MD5 password hash)."""
        try:
            return db_manager.execute_query(
                f"SELECT {PUBLIC_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def count_users(self) -> int:
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS total FROM user")[0]["total"]
        except DatabaseError:
            return 0

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update selected fields. None keeps a field; an empty tel clears it."""
        student_id = _clean(student_id)
        updates, params = [], []
        if name is not None:
            name = _clean(name)
            valid, message = validator.validate_name(name)
            if not valid:
                return False, message
            updates.append("Name = ?")
            params.append(name)
        if tel is not None:
            tel = _clean(tel)
            valid, message = validator.validate_tel(tel)
            if not valid:
                return False, message
            updates.append("tel = ?")
            params.append(tel or None)
        if password is not None:
            valid, message = validator.validate_password(password)
            if not valid:
                return False, message
            updates.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not updates:
            return False, "No changes were specified."
        try:
            with db_manager.transaction() as conn:
                if not fetch_all(conn, "SELECT 1 FROM user WHERE StudentId = ?", (student_id,)):
                    raise BusinessRuleError("User not found.")
                conn.execute(
                    f"UPDATE user SET {', '.join(updates)} WHERE StudentId = ?",
                    (*params, student_id),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_FAILURE_MESSAGE
        log_operation("update_user", auth_service.operator_id(), f"account {student_id} updated")
        return True, f"User {student_id} updated successfully."

    def set_role(self, student_id, is_admin):
        """Change a user's privilege level (administrator or regular user)."""
        student_id = _clean(student_id)
        try:
            with db_manager.transaction() as conn:
                rows = fetch_all(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if not rows:
                    raise BusinessRuleError("User not found.")
                currently_admin = int(rows[0]["IsAdmin"] or 0) == 1
                if currently_admin and not is_admin:
                    admins = fetch_all(conn, "SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")[0]["total"]
                    if admins <= 1:
                        raise BusinessRuleError("Cannot demote the last remaining administrator.")
                conn.execute("UPDATE user SET IsAdmin = ? WHERE StudentId = ?",
                             (1 if is_admin else 0, student_id))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_FAILURE_MESSAGE
        role = "administrator" if is_admin else "regular user"
        log_operation("set_role", auth_service.operator_id(), f"account {student_id} set to {role}")
        return True, f"User {student_id} is now a {role}."

    def delete_user(self, student_id):
        """Delete a user after checking there are no open loans or reservations."""
        student_id = _clean(student_id)
        try:
            with db_manager.transaction() as conn:
                rows = fetch_all(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if not rows:
                    raise BusinessRuleError("User not found.")
                loans = fetch_all(conn,
                                  "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                                  (student_id,))[0]["total"]
                if loans:
                    raise BusinessRuleError(f"User has {loans} book(s) on loan. Ask the user to return them first.")
                queued = fetch_all(conn,
                                   "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BookingState > 0",
                                   (student_id,))[0]["total"]
                if queued:
                    raise BusinessRuleError("User has active reservations. Cancel them before deleting the account.")
                if int(rows[0]["IsAdmin"] or 0) == 1:
                    admins = fetch_all(conn, "SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")[0]["total"]
                    if admins <= 1:
                        raise BusinessRuleError("Cannot delete the last remaining administrator.")
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_FAILURE_MESSAGE
        log_operation("delete_user", auth_service.operator_id(), f"account {student_id} deleted")
        return True, f"User {student_id} and their circulation history were deleted."


user_service = UserService()
