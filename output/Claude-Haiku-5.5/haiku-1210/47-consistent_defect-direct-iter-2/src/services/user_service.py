"""User account management (registration, lookup, update, roles, deletion)."""
from services.auth_service import auth_service
from utils.database import db_manager, tx_exec, tx_one
from utils.encrypt import encryptor
from utils.errors import BusinessError, DatabaseError
from utils.logger import log_error, log_operation
from utils.validators import validator

PUBLIC_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _actor():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


class UserService:
    @staticmethod
    def _count_admins(conn):
        return tx_one(conn, "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")["c"]

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        sid = _clean(student_id) or ""
        user_name = _clean(name) or ""
        pwd = "" if password is None else str(password)
        contact = _clean(tel)

        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        ok, error = validator.validate_name(user_name)
        if not ok:
            return False, error
        ok, error = validator.validate_password(pwd)
        if not ok:
            return False, error
        ok, error = validator.validate_tel(contact)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as conn:
                if tx_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    raise BusinessError("This student ID is already registered.")
                tx_exec(conn,
                        "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                        (sid, user_name, encryptor.md5_hash(pwd), contact))
            log_operation("USER_REGISTER", sid, f"registered user '{user_name}'")
            return True, f"Registration successful! Student ID: {sid}, Name: {user_name}."
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Registration failed because of a database error. Please try again."

    def get_user_by_id(self, student_id):
        """Return the public user record (no password hash) or None."""
        sid = _clean(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query(
                f"SELECT {PUBLIC_COLUMNS} FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        """Return all users (no password hashes)."""
        try:
            return db_manager.execute_query(f"SELECT {PUBLIC_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update selected fields. None means 'leave unchanged'. Returns (success, message)."""
        sid = _clean(student_id) or ""
        assignments, params, changed = [], [], []

        if name is not None:
            name = str(name).strip()
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(name)
            changed.append("name")

        if password is not None and str(password) != "":
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")

        if tel is not None:
            contact = _clean(tel)
            ok, error = validator.validate_tel(contact)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(contact)
            changed.append("contact")

        if not assignments:
            return False, "No changes were entered."
        try:
            with db_manager.transaction() as conn:
                if tx_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                    raise BusinessError("User not found.")
                tx_exec(conn,
                        "UPDATE user SET " + ", ".join(assignments)
                        + ", UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                        tuple(params) + (sid,))
            log_operation("USER_UPDATE", _actor(), f"updated {', '.join(changed)} of user {sid}")
            return True, f"User {sid} updated successfully ({', '.join(changed)})."
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Update failed because of a database error."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator rights. Returns (success, message)."""
        sid = _clean(student_id) or ""
        flag = 1 if is_admin else 0
        try:
            with db_manager.transaction() as conn:
                user = tx_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError("User not found.")
                if int(user["IsAdmin"] or 0) == flag:
                    raise BusinessError("The user already has this permission level.")
                if flag == 0 and self._count_admins(conn) <= 1:
                    raise BusinessError("Cannot remove administrator rights from the last administrator.")
                tx_exec(conn, "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                        (flag, sid))
            label = "administrator" if flag else "regular user"
            log_operation("USER_ROLE", _actor(), f"set user {sid} to {label}")
            return True, f"Permission for {sid} changed to {label}."
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Permission change failed because of a database error."

    def delete_user(self, student_id):
        """Delete a user and their circulation history. Returns (success, message)."""
        sid = _clean(student_id) or ""
        try:
            with db_manager.transaction() as conn:
                user = tx_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError("User not found.")
                if sid == _actor():
                    raise BusinessError("You cannot delete the account you are logged in with.")
                if int(user["IsAdmin"] or 0) == 1 and self._count_admins(conn) <= 1:
                    raise BusinessError("Cannot delete the last administrator account.")
                active = tx_one(conn,
                                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                                "AND (BorrowState = 1 OR BookingState > 0)", (sid,))["c"]
                if active:
                    raise BusinessError("This user still has active loans or reservations. "
                                        "Return the books and cancel the reservations first.")
                removed = tx_exec(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                tx_exec(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
            log_operation("USER_DELETE", _actor(), f"deleted user {sid} ({removed} history record(s))")
            return True, f"User {sid} deleted together with {removed} circulation record(s)."
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("USER_DELETE", str(exc))
            return False, "Deletion failed because of a database error."


user_service = UserService()
