"""User account management: registration, lookup, update, deletion and privilege changes."""
from services.auth_service import auth_service
from services.borrow_service import remove_reservation_entry
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


def _public(row):
    """Return a user record without the password hash."""
    if row is None:
        return None
    return {key: value for key, value in row.items() if key != "Password"}


def _clean_optional(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _failure(operation, exc):
    log_error(operation, str(exc))
    return False, "A database error occurred. Please try again later."


class UserService:
    """CRUD operations and role management for user accounts."""

    def _admin_count(self, conn):
        return db_manager.query_on(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")[0]["cnt"]

    def register_user(self, student_id, name, password, tel=None):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_name(name)
        if not ok:
            return False, msg
        ok, msg = validator.validate_password(password)
        if not ok:
            return False, msg
        contact = _clean_optional(tel)
        if contact is not None:
            ok, msg = validator.validate_contact(contact)
            if not ok:
                return False, msg
        sid = str(student_id).strip()
        full_name = str(name).strip()
        try:
            with db_manager.transaction() as conn:
                if db_manager.query_on(conn, "SELECT 1 FROM user WHERE StudentId = ?", (sid,)):
                    return False, f"Student ID '{sid}' is already registered."
                db_manager.update_on(
                    conn,
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, full_name, encryptor.md5_hash(password), contact),
                )
        except DatabaseError as exc:
            return _failure("USER_REGISTER", exc)
        log_operation("USER_REGISTER", auth_service.current_user, f"Registered user {sid}")
        return True, f"Registration successful! Welcome, {full_name} (Student ID: {sid})."

    def get_user_by_id(self, student_id):
        sid = _clean_optional(student_id)
        if sid is None:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return _public(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [_public(row) for row in rows]

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update fields. None keeps a value; tel='' clears the contact."""
        sid = _clean_optional(student_id)
        if sid is None:
            return False, "Student ID is required."
        if name is None and password is None and tel is None:
            return False, "No changes were provided."
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
        if tel is not None and str(tel).strip() != "":
            ok, msg = validator.validate_contact(str(tel).strip())
            if not ok:
                return False, msg
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    return False, f"User '{sid}' was not found."
                current = rows[0]
                new_name = str(name).strip() if name is not None else current["Name"]
                new_hash = encryptor.md5_hash(password) if password is not None else current["Password"]
                new_tel = current["tel"] if tel is None else _clean_optional(tel)
                db_manager.update_on(
                    conn,
                    "UPDATE user SET Name = ?, Password = ?, tel = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ?",
                    (new_name, new_hash, new_tel, sid),
                )
        except DatabaseError as exc:
            return _failure("USER_UPDATE", exc)
        log_operation("USER_UPDATE", auth_service.current_user, f"Updated user {sid}")
        return True, f"User '{sid}' updated successfully."

    def delete_user(self, student_id):
        sid = _clean_optional(student_id)
        if sid is None:
            return False, "Student ID is required."
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    return False, f"User '{sid}' was not found."
                loans = db_manager.query_on(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )[0]["cnt"]
                if loans:
                    return False, (f"User '{sid}' still has {loans} book(s) on loan. "
                                   "The books must be returned before deletion.")
                if rows[0]["IsAdmin"] == 1 and self._admin_count(conn) <= 1:
                    return False, "The last administrator account cannot be deleted."
                pending = db_manager.query_on(
                    conn,
                    "SELECT id, BookId, BookingState FROM user_book WHERE StudentId = ? "
                    "AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState DESC",
                    (sid,),
                )
                for entry in pending:
                    remove_reservation_entry(conn, entry["id"], entry["BookId"], entry["BookingState"])
                db_manager.update_on(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                db_manager.update_on(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            return _failure("USER_DELETE", exc)
        log_operation("USER_DELETE", auth_service.current_user, f"Deleted user {sid}")
        return True, f"User '{sid}' and their circulation history were deleted."

    def set_admin_flag(self, student_id, is_admin):
        """Change the privilege level of a user (True = administrator)."""
        sid = _clean_optional(student_id)
        if sid is None:
            return False, "Student ID is required."
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    return False, f"User '{sid}' was not found."
                currently_admin = rows[0]["IsAdmin"] == 1
                if currently_admin == bool(is_admin):
                    role = "an administrator" if is_admin else "a regular user"
                    return True, f"'{sid}' is already {role}."
                if currently_admin and self._admin_count(conn) <= 1:
                    return False, "At least one administrator must remain in the system."
                db_manager.update_on(
                    conn,
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, sid),
                )
        except DatabaseError as exc:
            return _failure("USER_PRIVILEGE", exc)
        role = "an administrator" if is_admin else "a regular user"
        log_operation("USER_PRIVILEGE", auth_service.current_user, f"Set {sid} to {role}")
        return True, f"'{sid}' is now {role}."


user_service = UserService()
