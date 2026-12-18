"""User account management (registration, query, update, permissions, deletion)."""
from services.auth_service import auth_service
from services.book_service import recalculate_inventory, renumber_queue
from utils.database import DB_UNAVAILABLE_MESSAGE, DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    """Manages user accounts. Passwords are stored only as MD5 hashes."""

    def _insert_user(self, sid, name, password_hash, is_admin, tel):
        try:
            with db_manager.transaction() as conn:
                exists = conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if exists is not None:
                    return False, f"Student ID '{sid}' is already registered."
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    (sid, name, password_hash, is_admin, tel))
        except DatabaseError:
            return False, DB_UNAVAILABLE_MESSAGE
        return True, ""

    def register_user(self, student_id, name, password, tel=None):
        sid = _clean(student_id)
        display_name = _clean(name)
        tel_text = _clean(tel) or None
        for ok, message in (validator.validate_student_id(sid),
                            validator.validate_name(display_name),
                            validator.validate_password(password),
                            validator.validate_tel(tel_text or "")):
            if not ok:
                return False, message
        ok, message = self._insert_user(sid, display_name, encryptor.md5_hash(password), 0, tel_text)
        if not ok:
            return False, message
        log_operation("register", sid, f"New user registered: {display_name}")
        return True, f"Registration successful! Welcome, {display_name}. Your student ID is {sid}."

    def add_user_record(self, student_id, name, password_hash, is_admin=0, tel=None):
        """Insert a user whose password is already an MD5 hash (used by data import)."""
        sid = _clean(student_id)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message
        ok, message = self._insert_user(sid, _clean(name), password_hash, 1 if is_admin else 0,
                                        _clean(tel) or None)
        if ok:
            log_operation("import_user", auth_service.actor_id(), f"Imported user {sid}")
        return ok, message

    @staticmethod
    def _strip_password(row):
        item = dict(row)
        item.pop("Password", None)
        return item

    def get_user_by_id(self, student_id):
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM user WHERE StudentId = ?", (_clean(student_id),))
        except DatabaseError:
            return None
        return self._strip_password(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [self._strip_password(row) for row in rows]

    def count_users(self):
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"]
        except DatabaseError:
            return 0

    def update_user(self, student_id, name=None, tel=None):
        sid = _clean(student_id)
        assignments, params = [], []
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(_clean(name))
        if tel is not None:
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(_clean(tel) or None)
        if not assignments:
            return False, "No changes were provided."
        sql = "UPDATE user SET " + ", ".join(assignments) + \
              ", UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?"
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    return False, f"User '{sid}' was not found."
                conn.execute(sql, tuple(params) + (sid,))
        except DatabaseError:
            return False, DB_UNAVAILABLE_MESSAGE
        log_operation("update_user", auth_service.actor_id(), f"Updated user {sid}")
        return True, f"User '{sid}' updated successfully."

    def reset_password(self, student_id, new_password):
        sid = _clean(student_id)
        ok, message = validator.validate_password(new_password)
        if not ok:
            return False, message
        try:
            count = db_manager.execute_update(
                "UPDATE user SET Password = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (encryptor.md5_hash(new_password), sid))
        except DatabaseError:
            return False, DB_UNAVAILABLE_MESSAGE
        if count == 0:
            return False, f"User '{sid}' was not found."
        log_operation("reset_password", auth_service.actor_id(), f"Reset password of {sid}")
        return True, f"Password for '{sid}' has been reset."

    def set_permission(self, student_id, is_admin):
        """Grant (True) or revoke (False) administrator privileges."""
        sid = _clean(student_id)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    return False, f"User '{sid}' was not found."
                if not is_admin and int(row["IsAdmin"] or 0) == 1:
                    admins = conn.execute(
                        "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
                    if admins <= 1:
                        return False, "At least one administrator must remain in the system."
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, sid))
        except DatabaseError:
            return False, DB_UNAVAILABLE_MESSAGE
        role = "administrator" if is_admin else "regular user"
        log_operation("change_permission", auth_service.actor_id(), f"{sid} set to {role}")
        return True, f"User '{sid}' is now a {role}."

    def delete_user(self, student_id, acting_id=None):
        sid = _clean(student_id)
        if acting_id is not None and sid == acting_id:
            return False, "You cannot delete the account you are currently logged in with."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    return False, f"User '{sid}' was not found."
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,)).fetchone()["c"]
                if active > 0:
                    return False, (f"User '{sid}' still has {active} unreturned book(s). "
                                   "Return them before deleting the account.")
                if int(row["IsAdmin"] or 0) == 1:
                    admins = conn.execute(
                        "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
                    if admins <= 1:
                        return False, "The last administrator account cannot be deleted."
                book_rows = conn.execute(
                    "SELECT DISTINCT BookId FROM user_book WHERE StudentId = ?", (sid,)).fetchall()
                affected = [r["BookId"] for r in book_rows]
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
                for book_id in affected:
                    renumber_queue(conn, book_id)
                    recalculate_inventory(conn, book_id)
        except DatabaseError:
            return False, DB_UNAVAILABLE_MESSAGE
        log_operation("delete_user", auth_service.actor_id(), f"Deleted user {sid}")
        return True, f"User '{sid}' and their circulation history were deleted."


user_service = UserService()
