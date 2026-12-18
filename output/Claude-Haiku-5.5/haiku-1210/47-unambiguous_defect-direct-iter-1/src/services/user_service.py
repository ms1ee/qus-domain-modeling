"""User management service: registration, queries, updates, permissions and deletion."""
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, query_rows, scalar
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    @staticmethod
    def _public(row):
        """Return a copy of a user row without the password hash."""
        if row is None:
            return None
        data = dict(row)
        data.pop("Password", None)
        return data

    @staticmethod
    def _fetch_raw(student_id):
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        return rows[0] if rows else None

    @staticmethod
    def _admin_count():
        return db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        sid = _clean(student_id)
        uname = _clean(name)
        contact = _clean(tel) or None
        checks = (
            validator.validate_student_id(sid),
            validator.validate_name(uname),
            validator.validate_password(password),
            validator.validate_tel(contact or ""),
        )
        for ok, message in checks:
            if not ok:
                return False, message
        try:
            if self._fetch_raw(sid) is not None:
                return False, f"Student ID {sid} is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, uname, encryptor.md5_hash(password), contact))
        except DatabaseError:
            return False, "Registration failed due to a database error. Please try again."
        log_operation("REGISTER", sid, "Regular user registered")
        return True, f"Registration successful! Student ID: {sid}, Name: {uname}."

    def get_user_by_id(self, student_id):
        """Return the user dict (without password) or None."""
        sid = _clean(student_id)
        if not sid:
            return None
        try:
            return self._public(self._fetch_raw(sid))
        except DatabaseError:
            return None

    def get_all_users(self):
        """Return all users (without password hashes) ordered by student ID."""
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [self._public(row) for row in rows]

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update selected fields. None means unchanged; an empty tel clears the contact."""
        sid = _clean(student_id)
        updates = {}
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            updates["Name"] = _clean(name)
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            updates["Password"] = encryptor.md5_hash(password)
        if tel is not None:
            contact = _clean(tel)
            if contact:
                ok, message = validator.validate_tel(contact)
                if not ok:
                    return False, message
            updates["tel"] = contact or None
        if not updates:
            return False, "No changes were specified."
        try:
            if self._fetch_raw(sid) is None:
                return False, "User not found."
            assignments = ", ".join(f"{column} = ?" for column in updates)
            db_manager.execute_update(
                f"UPDATE user SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (*updates.values(), sid))
        except DatabaseError:
            return False, "Update failed due to a database error."
        changed = ", ".join(column for column in updates if column != "Password")
        if "Password" in updates:
            changed = (changed + ", " if changed else "") + "password"
        log_operation("UPDATE_USER", auth_service.actor_id(), f"{sid} updated: {changed}")
        return True, "User information updated successfully."

    def set_admin_flag(self, student_id, is_admin):
        """Grant (True) or revoke (False) administrator privileges."""
        sid = _clean(student_id)
        try:
            user = self._fetch_raw(sid)
            if user is None:
                return False, "User not found."
            if not is_admin and user["IsAdmin"] == 1 and self._admin_count() <= 1:
                return False, "Cannot revoke administrator rights from the last administrator."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid))
        except DatabaseError:
            return False, "Permission change failed due to a database error."
        role = "administrator" if is_admin else "regular user"
        log_operation("PERMISSION", auth_service.actor_id(), f"{sid} set to {role}")
        return True, f"{sid} is now a {role}."

    def delete_user(self, student_id):
        """Delete a user. Users with active loans or reservations cannot be deleted."""
        sid = _clean(student_id)
        current = auth_service.current_user
        if current and current["StudentId"] == sid:
            return False, "You cannot delete the account you are currently logged in with."
        try:
            with db_manager.transaction() as conn:
                rows = query_rows(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    return False, "User not found."
                if rows[0]["IsAdmin"] == 1 and scalar(conn, "SELECT COUNT(*) FROM user WHERE IsAdmin = 1") <= 1:
                    return False, "Cannot delete the last administrator."
                active = scalar(
                    conn,
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,))
                if active:
                    return False, ("This user still has active loans or reservations. "
                                   "Return books and cancel reservations first.")
                conn.execute("DELETE FROM borrow_history WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Deletion failed due to a database error; no data was removed."
        log_operation("DELETE_USER", auth_service.actor_id(), f"User {sid} deleted")
        return True, f"User {sid} has been deleted."


user_service = UserService()
