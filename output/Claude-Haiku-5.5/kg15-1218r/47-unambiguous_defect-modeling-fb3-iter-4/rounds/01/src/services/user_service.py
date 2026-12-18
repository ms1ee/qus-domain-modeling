"""User management service: registration, CRUD and role permissions."""
from models.entities import User
from services import inventory
from utils.database import GENERIC_DB_ERROR, db_manager, db_safe
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    def __init__(self):
        self.db = db_manager

    def _operator(self):
        from services.auth_service import auth_service
        return auth_service.operator_id()

    def _validate_profile(self, student_id, name, password, tel):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_name(name)
        if not ok:
            return False, msg
        ok, msg = validator.validate_password(password)
        if not ok:
            return False, msg
        ok, msg = validator.validate_tel(tel)
        if not ok:
            return False, msg
        return True, ""

    def _create(self, student_id, name, password, tel, is_admin, operator):
        ok, msg = self._validate_profile(student_id, name, password, tel)
        if not ok:
            return False, msg
        sid = _clean(student_id)
        tel_value = _clean(tel) or None
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."
        self.db.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
            (sid, _clean(name), encryptor.md5_hash(password), 1 if is_admin else 0, tel_value),
        )
        role = "administrator" if is_admin else "regular user"
        log_operation("USER_CREATE", operator, f"student_id={sid} role={role}")
        return True, f"User '{sid}' ({_clean(name)}) created successfully as {role}."

    @db_safe((False, GENERIC_DB_ERROR))
    def register_user(self, student_id, name, password, tel=None):
        """Self-registration for regular users. Returns (bool success, str message)."""
        ok, msg = self._create(student_id, name, password, tel, False, _clean(student_id))
        if ok:
            return True, f"Registration successful! Welcome, {_clean(name)}. Your student ID is {_clean(student_id)}."
        return ok, msg

    @db_safe((False, GENERIC_DB_ERROR))
    def add_user(self, student_id, name, password, tel=None, is_admin=False):
        """Administrator-side creation of a user account."""
        return self._create(student_id, name, password, tel, bool(is_admin), self._operator())

    @db_safe(None)
    def get_user_by_id(self, student_id):
        rows = self.db.execute_query("SELECT * FROM user WHERE StudentId = ?", (_clean(student_id),))
        return User.from_row(rows[0]) if rows else None

    @db_safe(None)
    def get_all_users(self):
        rows = self.db.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    @db_safe((False, GENERIC_DB_ERROR))
    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update selected fields. None means unchanged; empty tel clears the contact."""
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, f"User '{sid}' was not found."
        assignments, params = [], []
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
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(_clean(tel) or None)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        self.db.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
            tuple(params + [sid]),
        )
        log_operation("USER_UPDATE", self._operator(), f"student_id={sid}")
        return True, f"User '{sid}' updated successfully."

    @db_safe((False, GENERIC_DB_ERROR))
    def set_user_role(self, student_id, is_admin):
        """Change the privilege level of a user."""
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, f"User '{sid}' was not found."
        if not is_admin and user.admin:
            admins = self.db.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
            if int(admins[0]["c"]) <= 1:
                return False, "Cannot remove administrator rights from the last administrator."
        self.db.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (1 if is_admin else 0, sid),
        )
        role = "administrator" if is_admin else "regular user"
        log_operation("PERMISSION_CHANGE", self._operator(), f"student_id={sid} new_role={role}")
        return True, f"User '{sid}' is now a {role}."

    @db_safe((False, GENERIC_DB_ERROR))
    def delete_user(self, student_id):
        """Delete a user. Users with unreturned books cannot be deleted."""
        sid = _clean(student_id)
        with self.db.transaction() as conn:
            user = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
            if user is None:
                return False, f"User '{sid}' was not found."
            loans = conn.execute(
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
            ).fetchone()
            if int(loans["c"]) > 0:
                return False, f"Cannot delete: user has {loans['c']} unreturned book(s)."
            if int(user["IsAdmin"] or 0) == 1:
                admins = conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()
                if int(admins["c"]) <= 1:
                    return False, "Cannot delete the last administrator account."
            queued = conn.execute(
                "SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0", (sid,)
            ).fetchall()
            book_ids = [row["BookId"] for row in queued]
            conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
            conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
            for book_id in book_ids:
                inventory.renumber_queue(conn, book_id)
                inventory.sync_book_counters(conn, book_id)
        log_operation("USER_DELETE", self._operator(), f"student_id={sid}")
        return True, f"User '{sid}' deleted successfully."


user_service = UserService()
