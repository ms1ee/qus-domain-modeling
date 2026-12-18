"""User account service: registration, lookup, update, role management and deletion."""
import re

from utils.database import DB_ERRORS, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator

# Password holds the stored MD5 hash (never the plaintext).
USER_COLUMNS = "StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime"
HASH_RE = re.compile(r"^[0-9a-fA-F]{32}$")
DB_FAILURE_MESSAGE = "A database error occurred. Please try again later."


def _fetch_user(conn, student_id):
    row = conn.execute("SELECT StudentId, Name, IsAdmin, tel FROM user WHERE StudentId = ?", (student_id,)).fetchone()
    return dict(row) if row else None


def _count_admins(conn):
    return conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. The password is stored as an MD5 hash."""
        return self._create_user(student_id, name, password, tel, is_admin=False, hashed=False, operator=student_id)

    def import_user(self, student_id, name, password, tel=None, is_admin=False, password_is_hashed=False):
        """Create a user from imported data (password may already be an MD5 hash)."""
        return self._create_user(
            student_id, name, password, tel,
            is_admin=is_admin, hashed=password_is_hashed, operator="import",
        )

    def _create_user(self, student_id, name, password, tel, is_admin, hashed, operator):
        student_id = clean_text(student_id)
        name = clean_text(name)
        tel = clean_text(tel) or None
        password = "" if password is None else str(password)

        checks = [
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_tel(tel),
        ]
        if hashed:
            if not HASH_RE.match(password):
                checks.append((False, "Password hash must be a 32-character hexadecimal MD5 digest."))
            stored = password.lower()
        else:
            checks.append(validator.validate_password(password))
            stored = encryptor.md5_hash(password)
        for ok, error in checks:
            if not ok:
                return False, error

        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (student_id,)).fetchone():
                    return False, f"Student ID '{student_id}' is already registered."
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    (student_id, name, stored, 1 if is_admin else 0, tel),
                )
        except DB_ERRORS as exc:
            log_error("create_user", f"{student_id}: {exc}")
            return False, DB_FAILURE_MESSAGE

        log_operation("create_user", operator, f"account={student_id} admin={bool(is_admin)}")
        return True, f"Registration successful! Welcome, {name}. Your student ID is {student_id}."

    def get_user_by_id(self, student_id):
        """Return the user record (Password holds the MD5 hash) or None."""
        try:
            rows = db_manager.execute_query(
                f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (clean_text(student_id),)
            )
        except DB_ERRORS:
            return None
        return rows[0] if rows else None

    def get_user_credentials(self, student_id):
        """Return the stored credentials row (including password hash) for login checks."""
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin FROM user WHERE StudentId = ?",
                (clean_text(student_id),),
            )
        except DB_ERRORS:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")
        except DB_ERRORS:
            return []

    def count_users(self):
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"]
        except DB_ERRORS:
            return 0

    def update_user(self, student_id, name=None, password=None, tel=None, operator_id=None):
        """Update name, password and/or contact. None means 'leave unchanged'."""
        sid = clean_text(student_id)
        updates = {}
        if name is not None:
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            updates["Name"] = clean_text(name)
        if password is not None and str(password) != "":
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            updates["Password"] = encryptor.md5_hash(password)
        if tel is not None:
            ok, error = validator.validate_tel(tel)
            if not ok:
                return False, error
            updates["tel"] = clean_text(tel) or None
        if not updates:
            return False, "No changes were provided."

        try:
            with db_manager.transaction() as conn:
                if _fetch_user(conn, sid) is None:
                    return False, f"User {sid} does not exist."
                set_clause = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE user SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    [*updates.values(), sid],
                )
        except DB_ERRORS as exc:
            log_error("update_user", f"{sid}: {exc}")
            return False, DB_FAILURE_MESSAGE

        log_operation("update_user", operator_id or sid, f"account={sid} fields={','.join(updates.keys())}")
        return True, f"User {sid} updated successfully."

    def set_user_role(self, student_id, is_admin, operator_id=None):
        """Grant or revoke administrator rights."""
        sid = clean_text(student_id)
        try:
            with db_manager.transaction() as conn:
                user = _fetch_user(conn, sid)
                if user is None:
                    return False, f"User {sid} does not exist."
                if not is_admin:
                    if operator_id and sid == operator_id:
                        return False, "You cannot remove your own administrator rights."
                    if user["IsAdmin"] == 1 and _count_admins(conn) <= 1:
                        return False, "At least one administrator must remain in the system."
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, sid),
                )
        except DB_ERRORS as exc:
            log_error("set_user_role", f"{sid}: {exc}")
            return False, DB_FAILURE_MESSAGE

        role = "an administrator" if is_admin else "a regular user"
        log_operation("set_role", operator_id or sid, f"account={sid} role={role}")
        return True, f"User {sid} is now {role}."

    def delete_user(self, student_id, operator_id=None):
        """Delete a user. Active loans are returned to stock and reservations are removed."""
        sid = clean_text(student_id)
        if not sid:
            return False, "Student ID cannot be empty."
        if operator_id and sid == operator_id:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                user = _fetch_user(conn, sid)
                if user is None:
                    return False, f"User {sid} does not exist."
                if user["IsAdmin"] == 1 and _count_admins(conn) <= 1:
                    return False, "The last administrator account cannot be deleted."
                loans = conn.execute(
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchall()
                for row in loans:
                    conn.execute(
                        "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                        (row["BookId"],),
                    )
                reservations = conn.execute(
                    "SELECT BookId, BookingState FROM user_book WHERE StudentId = ? AND BookingState > 0", (sid,)
                ).fetchall()
                for row in reservations:
                    conn.execute(
                        "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                        (row["BookId"],),
                    )
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
                        (row["BookId"], row["BookingState"]),
                    )
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DB_ERRORS as exc:
            log_error("delete_user", f"{sid}: {exc}")
            return False, DB_FAILURE_MESSAGE

        log_operation("delete_user", operator_id or sid, f"account={sid} deleted")
        return True, f"User {sid} has been deleted."


user_service = UserService()
