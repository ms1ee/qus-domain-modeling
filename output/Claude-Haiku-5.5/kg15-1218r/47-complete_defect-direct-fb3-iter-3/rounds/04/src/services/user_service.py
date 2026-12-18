"""User account management services (registration, CRUD, permissions)."""
from services.auth_service import auth_service
from services.inventory import sync_reservation_queue
from utils.database import DatabaseError, TransactionRejected, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import first_error, validator

DB_ERROR = "The operation could not be completed due to a database error. No changes were made."


class UserService:
    """CRUD and permission operations on user accounts."""

    @staticmethod
    def _find(student_id):
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        return rows[0] if rows else None

    def get_user_by_id(self, student_id):
        """Return the user record (dict) or None."""
        if not student_id:
            return None
        try:
            return self._find(str(student_id).strip())
        except DatabaseError:
            return None

    def get_all_users(self):
        """Return all user records (list of dicts)."""
        try:
            return db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def add_user(self, student_id, name, password, tel=None, is_admin=False):
        """Create a user with an MD5-hashed password. Returns (bool, message)."""
        error = first_error(
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_contact(tel),
        )
        if error:
            return False, error
        sid = str(student_id).strip()
        clean_name = str(name).strip()
        clean_tel = str(tel).strip() if tel and str(tel).strip() else None
        try:
            if self._find(sid):
                return False, f"Student ID '{sid}' already exists."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, clean_name, encryptor.md5_hash(password), 1 if is_admin else 0, clean_tel),
            )
        except DatabaseError:
            return False, DB_ERROR
        log_operation("USER_ADD", auth_service.operator_id(), f"Created user {sid}, admin={bool(is_admin)}")
        return True, f"User '{sid}' ({clean_name}) was registered successfully."

    def register_user(self, student_id, name, password, tel=None):
        """Self-registration of a regular user. Returns (bool, message)."""
        return self.add_user(student_id, name, password, tel=tel, is_admin=False)

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update selected fields of a user. None means 'keep current value'."""
        sid = str(student_id).strip()
        try:
            user = self._find(sid)
        except DatabaseError:
            return False, DB_ERROR
        if not user:
            return False, f"User '{sid}' was not found."
        assignments, params, changed = [], [], []
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(str(name).strip())
            changed.append("name")
        if password is not None and str(password) != "":
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if tel is not None:
            ok, message = validator.validate_contact(tel)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(str(tel).strip() or None)
            changed.append("contact")
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
            )
        except DatabaseError:
            return False, DB_ERROR
        log_operation("USER_UPDATE", auth_service.operator_id(), f"Updated {sid}: {', '.join(changed)}")
        return True, f"User '{sid}' was updated successfully."

    def set_permission(self, student_id, is_admin):
        """Grant or revoke administrator rights. Returns (bool, message)."""
        sid = str(student_id).strip()
        current = auth_service.current_user
        if current and current["StudentId"] == sid:
            return False, "You cannot change your own permission level."
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    raise TransactionRejected(f"User '{sid}' was not found.")
                if not is_admin and int(rows[0]["IsAdmin"] or 0) == 1:
                    admins = db_manager.query_on(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")[0]["cnt"]
                    if admins <= 1:
                        raise TransactionRejected("Cannot remove administrator rights from the last administrator.")
                db_manager.update_on(
                    conn,
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, sid),
                )
        except TransactionRejected as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR
        role = "administrator" if is_admin else "regular user"
        log_operation("PERMISSION_CHANGE", auth_service.operator_id(), f"User {sid} set to {role}")
        return True, f"Permission for '{sid}' changed to {role}."

    def delete_user(self, student_id):
        """Delete a user. Blocked for self, last admin, or users with unreturned books."""
        sid = str(student_id).strip()
        current = auth_service.current_user
        if current and current["StudentId"] == sid:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    raise TransactionRejected(f"User '{sid}' was not found.")
                if int(rows[0]["IsAdmin"] or 0) == 1:
                    admins = db_manager.query_on(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")[0]["cnt"]
                    if admins <= 1:
                        raise TransactionRejected("Cannot delete the last administrator account.")
                loans = db_manager.query_on(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )[0]["cnt"]
                if loans:
                    raise TransactionRejected(
                        f"User has {loans} unreturned book(s). The books must be returned first."
                    )
                reserved_books = db_manager.query_on(
                    conn,
                    "SELECT DISTINCT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0",
                    (sid,),
                )
                db_manager.update_on(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
                for row in reserved_books:
                    sync_reservation_queue(conn, row["BookId"])
        except TransactionRejected as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR
        log_operation("USER_DELETE", auth_service.operator_id(), f"Deleted user {sid}")
        return True, f"User '{sid}' was deleted."


user_service = UserService()
