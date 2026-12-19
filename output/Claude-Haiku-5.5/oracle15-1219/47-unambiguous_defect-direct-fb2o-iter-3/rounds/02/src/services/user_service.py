"""User account service: registration, CRUD and permission management."""
from services.inventory import remove_from_queue
from services.session import actor
from utils.database import DatabaseError, db_manager, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_user_credentials(self, student_id):
        """Return the user row including the hashed password (used only for login)."""
        sid = _clean(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def count_users(self):
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")[0]["cnt"]
        except DatabaseError:
            return 0

    def create_user(self, student_id, name, password, tel=None, is_admin=False):
        """Create an account. Returns (success, message)."""
        sid = _clean(student_id)
        nm = _clean(name)
        tel_value = _clean(tel) or None
        for ok, msg in (validator.validate_student_id(sid), validator.validate_name(nm),
                        validator.validate_password(password), validator.validate_contact(tel_value)):
            if not ok:
                return False, msg
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, f"Student ID '{sid}' is already registered."
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    (sid, nm, encryptor.md5_hash(password), 1 if is_admin else 0, tel_value),
                )
        except DatabaseError as exc:
            log_error("create_user", str(exc))
            return False, "Registration failed because of a database error. Please try again later."
        log_operation("create_user", actor(), f"student_id={sid} admin={bool(is_admin)}")
        role = "administrator" if is_admin else "regular user"
        return True, f"Registration successful! Welcome, {nm}. Your student ID is {sid} ({role})."

    def register_user(self, student_id, name, password, tel=None):
        """Self-registration of a regular user. Returns (success, message)."""
        return self.create_user(student_id, name, password, tel, is_admin=False)

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update the given fields (None means unchanged). Returns (success, message)."""
        sid = _clean(student_id)
        assignments = []
        params = []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(_clean(name))
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, msg = validator.validate_contact(tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(_clean(tel) or None)
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        try:
            with db_manager.transaction() as conn:
                if not fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, f"User '{sid}' was not found."
                conn.execute(f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                             tuple(params) + (sid,))
        except DatabaseError as exc:
            log_error("update_user", str(exc))
            return False, "Update failed because of a database error."
        log_operation("update_user", actor(), f"student_id={sid}")
        return True, f"User '{sid}' updated successfully."

    def delete_user(self, student_id):
        """Delete a user. Users with unreturned books cannot be deleted. Returns (success, message)."""
        sid = _clean(student_id)
        try:
            with db_manager.transaction() as conn:
                if not fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, f"User '{sid}' was not found."
                active = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user_book "
                                         "WHERE StudentId = ? AND BorrowState = 1", (sid,))["cnt"]
                if active:
                    return False, (f"User '{sid}' still has {active} unreturned book(s). "
                                   "Deletion refused.")
                queued = conn.execute("SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0",
                                      (sid,)).fetchall()
                for row in queued:
                    remove_from_queue(conn, sid, row["BookId"])
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            log_error("delete_user", str(exc))
            return False, "Deletion failed because of a database error."
        log_operation("delete_user", actor(), f"student_id={sid}")
        return True, f"User '{sid}' and related records were deleted."

    def set_admin_status(self, student_id, is_admin):
        """Grant or revoke the administrator role. Returns (success, message)."""
        sid = _clean(student_id)
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    return False, f"User '{sid}' was not found."
                if not is_admin and user["IsAdmin"]:
                    admins = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")["cnt"]
                    if admins <= 1:
                        return False, "The last administrator cannot be demoted."
                conn.execute("UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                             (1 if is_admin else 0, sid))
        except DatabaseError as exc:
            log_error("set_admin_status", str(exc))
            return False, "Permission update failed because of a database error."
        role = "administrator" if is_admin else "regular user"
        log_operation("set_permission", actor(), f"student_id={sid} role={role}")
        return True, f"User '{sid}' is now a {role}."


user_service = UserService()
