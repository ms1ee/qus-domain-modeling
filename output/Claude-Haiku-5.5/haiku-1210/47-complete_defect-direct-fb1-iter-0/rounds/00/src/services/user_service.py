"""User account management: registration, lookup, updates, roles and deletion."""
import hmac

from utils.database import DatabaseError, TransactionAbort, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

SAFE_USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


class UserService:
    """User CRUD and permission operations. Admin checks are performed by the menus."""

    def register_user(self, student_id, name, password, tel=None):
        student_id = _clean(student_id)
        name = _clean(name)
        tel = _clean(tel)
        checks = (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        )
        for ok, error in checks:
            if not ok:
                return False, error
        try:
            with db_manager.transaction() as conn:
                if db_manager.query_tx(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)):
                    raise TransactionAbort("This student ID is already registered.")
                db_manager.update_tx(
                    conn,
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (student_id, name, encryptor.md5_hash(password), tel),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Registration failed because of a database error. Please try again."
        log_operation("REGISTER", student_id, "New user registered")
        return True, f"Registration successful! Welcome, {name}. Your student ID is {student_id}."

    def get_user_by_id(self, student_id):
        """Return the user record (without the password hash) or None."""
        student_id = _clean(student_id)
        if not student_id:
            return None
        rows = db_manager.execute_query(f"SELECT {SAFE_USER_COLUMNS} FROM user WHERE StudentId = ?", (student_id,))
        return rows[0] if rows else None

    def verify_credentials(self, student_id, password):
        """Return the user record if the password matches its MD5 hash, otherwise None."""
        student_id = _clean(student_id)
        if not student_id or password is None:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        if not rows:
            return None
        user = rows[0]
        if hmac.compare_digest(str(user["Password"]), encryptor.md5_hash(password)):
            return {key: value for key, value in user.items() if key != "Password"}
        return None

    def get_all_users(self):
        return db_manager.execute_query(f"SELECT {SAFE_USER_COLUMNS} FROM user ORDER BY StudentId")

    def get_user_count(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")
        return int(rows[0]["cnt"]) if rows else 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update any of name, password, tel. Fields passed as None are left unchanged."""
        student_id = _clean(student_id)
        if not student_id:
            return False, "Student ID is required."
        assignments = []
        params = []
        if name is not None:
            name = _clean(name)
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(name)
        if password is not None and str(password) != "":
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            tel = _clean(tel)
            ok, error = validator.validate_tel(tel)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(tel)
        if not assignments:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                if not db_manager.query_tx(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)):
                    raise TransactionAbort("User not found.")
                db_manager.update_tx(
                    conn,
                    f"UPDATE user SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    tuple(params) + (student_id,),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("USER_UPDATE", student_id, "User information updated")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges."""
        student_id = _clean(student_id)
        if not student_id:
            return False, "Student ID is required."
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_tx(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if not rows:
                    raise TransactionAbort("User not found.")
                if not is_admin and int(rows[0]["IsAdmin"]) == 1 and self._admin_count(conn) <= 1:
                    raise TransactionAbort("Cannot revoke administrator rights from the last administrator.")
                db_manager.update_tx(
                    conn,
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, student_id),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Role update failed because of a database error."
        log_operation("USER_ROLE", student_id, f"Administrator flag set to {1 if is_admin else 0}")
        role = "administrator" if is_admin else "regular user"
        return True, f"User {student_id} is now a {role}."

    def delete_user(self, student_id):
        """Delete a user and their circulation history. Refused while books are on loan or reserved."""
        student_id = _clean(student_id)
        if not student_id:
            return False, "Student ID is required."
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_tx(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if not rows:
                    raise TransactionAbort("User not found.")
                active = db_manager.query_tx(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (student_id,),
                )
                if active and active[0]["cnt"]:
                    raise TransactionAbort("This user has unreturned books or active reservations and cannot be deleted.")
                if int(rows[0]["IsAdmin"]) == 1 and self._admin_count(conn) <= 1:
                    raise TransactionAbort("Cannot delete the last administrator.")
                db_manager.update_tx(conn, "DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                db_manager.update_tx(conn, "DELETE FROM user WHERE StudentId = ?", (student_id,))
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("USER_DELETE", student_id, "User deleted")
        return True, f"User {student_id} and their circulation records were deleted."

    @staticmethod
    def _admin_count(conn):
        rows = db_manager.query_tx(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
        return int(rows[0]["cnt"]) if rows else 0


user_service = UserService()
