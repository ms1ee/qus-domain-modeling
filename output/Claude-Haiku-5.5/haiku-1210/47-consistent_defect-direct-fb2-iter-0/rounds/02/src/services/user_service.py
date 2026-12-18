"""User account management: registration, lookup, updates, deletion, and privileges."""

from services.auth_service import auth_service
from services.book_service import compact_reservation_queue
from utils.database import DB_ERRORS, BusinessRuleError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator

PUBLIC_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


class UserService:
    """Business operations on the user table. Passwords are stored as MD5 hashes."""

    @staticmethod
    def _safe_query(sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DB_ERRORS:
            return []

    def register_user(self, student_id, name, password, tel=None) -> tuple:
        """Register a regular user. Returns (success, message)."""
        sid = clean_text(student_id) or ""
        uname = clean_text(name) or ""
        contact = clean_text(tel)
        for ok, error in (
            validator.validate_student_id(sid),
            validator.validate_name(uname),
            validator.validate_password(password),
            validator.validate_tel(contact or ""),
        ):
            if not ok:
                return False, error
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone():
                    raise BusinessRuleError(f"Student ID {sid} is already registered.")
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, uname, encryptor.md5_hash(password), contact),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("register_user", str(exc))
            return False, "Registration failed due to a database error."
        log_operation("register_user", sid, f"name={uname}")
        return True, f"Registration successful! Welcome, {uname}. Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        """Return a user record (without password) or None."""
        sid = clean_text(student_id)
        if not sid:
            return None
        rows = self._safe_query(f"SELECT {PUBLIC_COLUMNS} FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def get_all_users(self) -> list:
        """All users (without password hashes), ordered by student ID."""
        return self._safe_query(f"SELECT {PUBLIC_COLUMNS} FROM user ORDER BY StudentId")

    def count_users(self) -> int:
        rows = self._safe_query("SELECT COUNT(*) AS n FROM user")
        return int(rows[0]["n"]) if rows else 0

    def update_user(self, student_id, name=None, tel=None, password=None) -> tuple:
        """Update name, contact, or password. None keeps the current value."""
        sid = clean_text(student_id) or ""
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(clean_text(name))
        if tel is not None:
            ok, error = validator.validate_tel(tel)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(clean_text(tel))
        if password is not None:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        try:
            with db_manager.transaction() as conn:
                conn.execute(
                    f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                    (*params, sid),
                )
        except DB_ERRORS as exc:
            log_error("update_user", str(exc))
            return False, "Update failed due to a database error."
        log_operation("update_user", auth_service.actor_id(), f"student_id={sid}")
        return True, f"User {sid} updated successfully."

    def delete_user(self, student_id) -> tuple:
        """Delete a user who has no unreturned books. Returns (success, message)."""
        sid = clean_text(student_id) or ""
        current = auth_service.current_user
        if current and current["StudentId"] == sid:
            return False, "You cannot delete the account you are logged into."
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise BusinessRuleError("User not found.")
                active = conn.execute(
                    "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                ).fetchone()["n"]
                if active:
                    raise BusinessRuleError(
                        f"User still has {active} unreturned book(s) and cannot be deleted."
                    )
                reserved = conn.execute(
                    "SELECT BookId, COUNT(*) AS n FROM user_book "
                    "WHERE StudentId = ? AND BookingState > 0 GROUP BY BookId",
                    (sid,),
                ).fetchall()
                for row in reserved:
                    conn.execute(
                        "UPDATE book SET NumBookinged = NumBookinged - ? WHERE BookId = ?",
                        (row["n"], row["BookId"]),
                    )
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                for row in reserved:
                    compact_reservation_queue(conn, row["BookId"])
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("delete_user", str(exc))
            return False, "Deletion failed due to a database error."
        log_operation("delete_user", auth_service.actor_id(), f"student_id={sid}")
        return True, f"User {sid} deleted successfully."

    def set_privilege(self, student_id, is_admin: bool) -> tuple:
        """Grant or revoke administrator privileges. Returns (success, message)."""
        sid = clean_text(student_id) or ""
        target = 1 if is_admin else 0
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    raise BusinessRuleError("User not found.")
                if int(row["IsAdmin"] or 0) == target:
                    raise BusinessRuleError("The user already has this privilege level.")
                if target == 0:
                    admins = conn.execute("SELECT COUNT(*) AS n FROM user WHERE IsAdmin = 1").fetchone()["n"]
                    if admins <= 1:
                        raise BusinessRuleError("Cannot remove the last administrator.")
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (target, sid),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("set_privilege", str(exc))
            return False, "Update failed due to a database error."
        if auth_service.current_user and auth_service.current_user["StudentId"] == sid:
            auth_service.current_user["IsAdmin"] = target
        role = "administrator" if target else "regular user"
        log_operation("set_privilege", auth_service.actor_id(), f"student_id={sid} role={role}")
        return True, f"User {sid} is now a {role}."


user_service = UserService()
