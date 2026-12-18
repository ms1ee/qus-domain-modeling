"""User management service (CRUD on user accounts, roles, registration)."""
from utils.database import (
    BusinessRuleError,
    DatabaseError,
    db_manager,
    query_on,
    reorder_reservation_queue,
    update_on,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

PUBLIC_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        sid = _clean(student_id)
        name_clean = _clean(name)
        tel_clean = _clean(tel)
        for ok, err in (
            validator.validate_student_id(sid),
            validator.validate_name(name_clean),
            validator.validate_password(password),
            validator.validate_tel(tel_clean),
        ):
            if not ok:
                return False, err
        try:
            existing = db_manager.execute_query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
            if existing:
                return False, f"Student ID '{sid}' is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, name_clean, encryptor.md5_hash(password), tel_clean or None),
            )
        except DatabaseError:
            return False, "Registration failed because of a database error."
        log_operation("register_user", sid, "new regular user registered")
        return True, f"Registration successful! Welcome, {name_clean} (student ID: {sid})."

    def get_user_by_id(self, student_id):
        """Return the user dict (without password) or None."""
        try:
            rows = db_manager.execute_query(
                f"SELECT {PUBLIC_COLUMNS} FROM user WHERE StudentId = ?", (_clean(student_id),)
            )
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        """Return all users (without passwords), sorted by student ID."""
        try:
            return db_manager.execute_query(f"SELECT {PUBLIC_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def count_users(self):
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"]
        except DatabaseError:
            return 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None means 'keep'. Returns (success, message)."""
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        sets, params = [], []
        if name is not None:
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            sets.append("Name = ?")
            params.append(_clean(name))
        if password is not None and password != "":
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            sets.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, err = validator.validate_tel(tel)
            if not ok:
                return False, err
            sets.append("tel = ?")
            params.append(_clean(tel) or None)
        if not sets:
            return False, "Nothing to update."
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(sets)}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                tuple(params),
            )
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("update_user", sid, "user information updated")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges. Returns (success, message)."""
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        flag = 1 if is_admin else 0
        try:
            if flag == 0 and int(user["IsAdmin"] or 0) == 1 and self._admin_count() <= 1:
                return False, "Cannot revoke the last administrator."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (flag, sid),
            )
        except DatabaseError:
            return False, "Role update failed because of a database error."
        role = "administrator" if flag else "regular user"
        log_operation("set_user_role", sid, f"role set to {role}")
        return True, f"User '{sid}' is now a {role}."

    def _admin_count(self):
        return db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]

    def delete_user(self, student_id):
        """Delete a user. Refused while the user has books on loan. Returns (success, message)."""
        sid = _clean(student_id)
        try:
            with db_manager.transaction() as conn:
                users = query_on(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not users:
                    raise BusinessRuleError("User not found.")
                active = query_on(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )[0]["c"]
                if active > 0:
                    raise BusinessRuleError("This user still has borrowed books. They must return them first.")
                if int(users[0]["IsAdmin"] or 0) == 1:
                    admins = query_on(conn, "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]
                    if admins <= 1:
                        raise BusinessRuleError("Cannot delete the last administrator.")
                queued_books = [
                    r["BookId"]
                    for r in query_on(
                        conn,
                        "SELECT DISTINCT BookId FROM user_book WHERE StudentId = ? "
                        "AND BorrowState = 0 AND BookingState > 0",
                        (sid,),
                    )
                ]
                update_on(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                update_on(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
                for book_id in queued_books:
                    reorder_reservation_queue(conn, book_id)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        except Exception as exc:  # noqa: BLE001
            log_error("delete_user", str(exc))
            return False, "Deletion failed due to an unexpected error."
        log_operation("delete_user", sid, "user and related records deleted")
        return True, f"User '{sid}' and related records were deleted."


user_service = UserService()
