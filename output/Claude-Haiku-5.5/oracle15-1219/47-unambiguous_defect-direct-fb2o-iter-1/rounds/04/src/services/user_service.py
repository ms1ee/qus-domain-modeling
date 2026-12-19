"""User account management: registration, lookup, update, deletion and roles."""
from utils.database import (
    DatabaseError,
    TransactionAbort,
    compact_reservation_queue,
    count_active_loans,
    db_manager,
    query_on,
    update_on,
)
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

USER_PUBLIC_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _operator():
    from services.auth_service import current_operator  # lazy import avoids circular dependency
    return current_operator()


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        student_id = str(student_id or "").strip()
        name = str(name or "").strip()
        tel = str(tel).strip() if tel is not None and str(tel).strip() else None
        checks = [
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ]
        for ok, msg in checks:
            if not ok:
                return False, msg
        try:
            with db_manager.transaction() as conn:
                if query_on(conn, "SELECT 1 FROM user WHERE StudentId = ?", (student_id,)):
                    raise TransactionAbort("This student ID is already registered.")
                update_on(
                    conn,
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (student_id, name, encryptor.md5_hash(password), tel),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Registration failed because of a database error."
        log_operation("register", student_id, f"name={name}")
        return True, f"Registration successful! Welcome, {name}. Your student ID is {student_id}."

    def get_user_by_id(self, student_id):
        """Return the user row (dict) or None."""
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?",
                                            (str(student_id or "").strip(),))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        """Return all users without password hashes."""
        try:
            return db_manager.execute_query(
                f"SELECT {USER_PUBLIC_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None means keep the current value."""
        student_id = str(student_id or "").strip()
        assignments, params = [], []
        if name is not None:
            ok, msg = validator.validate_name(name.strip())
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(name.strip())
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, msg = validator.validate_tel(tel.strip())
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(tel.strip() or None)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        try:
            affected = db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                tuple(params) + (student_id,))
        except DatabaseError:
            return False, "Update failed because of a database error."
        if affected == 0:
            return False, "User not found."
        log_operation("update_user", _operator(), f"target={student_id} changed={len(assignments) - 1} field(s)")
        return True, "User information updated successfully."

    def delete_user(self, student_id):
        """Delete a user. Refused while the user still has unreturned books."""
        student_id = str(student_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                if not query_on(conn, "SELECT 1 FROM user WHERE StudentId = ?", (student_id,)):
                    raise TransactionAbort("User not found.")
                active = count_active_loans(conn, student_id)
                if active > 0:
                    raise TransactionAbort(
                        f"User still has {active} unreturned book(s). Ask them to return the books first.")
                reserved = query_on(
                    conn,
                    "SELECT DISTINCT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0",
                    (student_id,))
                update_on(conn, "DELETE FROM user WHERE StudentId = ?", (student_id,))
                for row in reserved:
                    compact_reservation_queue(conn, row["BookId"])
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("delete_user", _operator(), f"target={student_id}")
        return True, f"User {student_id} deleted."

    def set_user_role(self, student_id, is_admin):
        """Grant (True) or revoke (False) administrator privileges."""
        student_id = str(student_id or "").strip()
        try:
            affected = db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, student_id))
        except DatabaseError:
            return False, "Role update failed because of a database error."
        if affected == 0:
            return False, "User not found."
        role = "an administrator" if is_admin else "a regular user"
        log_operation("set_role", _operator(), f"target={student_id} role={role}")
        return True, f"User {student_id} is now {role}."


user_service = UserService()
