"""User account management: registration, lookup, update, roles and deletion."""
from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD
from models.records import Record
from utils.database import db_manager, safe_operation
from utils.encrypt import encryptor
from utils.logger import log_operation, log_system_event
from utils.validators import validator

DB_FAILURE = "Operation failed due to a database error."


def _clean(value):
    return "" if value is None else str(value).strip()


def _is_truthy(value):
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "y")
    return bool(value)


class UserService:
    """Business logic for user accounts. Permission checks are done by the menus."""

    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return Record(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [Record(row) for row in rows]

    def _count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
        return int(rows[0]["cnt"]) if rows else 0

    def _count_active_loans(self, student_id):
        rows = db_manager.execute_query(
            "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
            (student_id,))
        return int(rows[0]["cnt"]) if rows else 0

    @safe_operation(DB_FAILURE)
    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        sid = _clean(student_id)
        uname = _clean(name)
        tel_text = _clean(tel)
        for ok, error in (validator.validate_student_id(sid),
                          validator.validate_name(uname),
                          validator.validate_password(password),
                          validator.validate_tel(tel_text)):
            if not ok:
                return False, error
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."
        db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (sid, uname, encryptor.md5_hash(password), tel_text or None))
        log_operation("register user", sid, f"name={uname}")
        return True, f"Registration successful! Welcome, {uname}. Your student ID is {sid}."

    @safe_operation(DB_FAILURE)
    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. Returns (bool, str)."""
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, f"Student ID '{sid}' does not exist."
        assignments, params, changed = [], [], []
        if name is not None:
            uname = _clean(name)
            ok, error = validator.validate_name(uname)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(uname)
            changed.append("name")
        if password is not None:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if tel is not None:
            tel_text = _clean(tel)
            ok, error = validator.validate_tel(tel_text)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(tel_text or None)
            changed.append("contact")
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", params)
        log_operation("update user", sid, f"fields={','.join(changed)}")
        return True, f"User '{sid}' updated successfully."

    @safe_operation(DB_FAILURE)
    def set_user_role(self, student_id, is_admin, actor_id=None):
        """Grant or revoke administrator privileges. Returns (bool, str)."""
        sid = _clean(student_id)
        target = self.get_user_by_id(sid)
        if target is None:
            return False, f"Student ID '{sid}' does not exist."
        if actor_id is not None and _clean(actor_id) == sid:
            return False, "You cannot change your own role."
        make_admin = _is_truthy(is_admin)
        currently_admin = int(target.IsAdmin or 0) == 1
        if currently_admin and not make_admin and self._count_admins() <= 1:
            return False, "At least one administrator must remain in the system."
        db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (1 if make_admin else 0, sid))
        role = "administrator" if make_admin else "regular user"
        log_operation("change role", _clean(actor_id) or "system", f"{sid} -> {role}")
        return True, f"User '{sid}' is now a {role}."

    @safe_operation(DB_FAILURE)
    def delete_user(self, student_id, actor_id=None):
        """Delete a user. Refused while the user has borrowed books. Returns (bool, str)."""
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, f"Student ID '{sid}' does not exist."
        if actor_id is not None and _clean(actor_id) == sid:
            return False, "You cannot delete the account you are logged in with."
        active = self._count_active_loans(sid)
        if active:
            return False, (f"This user still has {active} borrowed book(s). "
                           "They must return them before the account can be deleted.")
        with db_manager.transaction() as conn:
            reservations = conn.execute(
                "SELECT BookId, BookingState FROM user_book "
                "WHERE StudentId = ? AND BorrowState = 0 AND BookingState > 0",
                (sid,)).fetchall()
            for res in reservations:
                conn.execute(
                    "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 "
                    "THEN NumBookinged - 1 ELSE 0 END WHERE BookId = ?", (res["BookId"],))
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1 "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
                    (res["BookId"], res["BookingState"]))
            conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        log_operation("delete user", _clean(actor_id) or "system", f"student_id={sid}")
        return True, f"User '{sid}' has been deleted."

    def ensure_default_admin(self):
        """Create the default administrator when none exists. Returns True if created."""
        if self._count_admins() > 0:
            return False
        if self.get_user_by_id(DEFAULT_ADMIN_ID) is not None:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = 1, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (DEFAULT_ADMIN_ID,))
        else:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin) VALUES (?, ?, ?, 1)",
                (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME,
                 encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)))
        log_system_event("default administrator", f"created account '{DEFAULT_ADMIN_ID}'")
        return True


user_service = UserService()
