"""User account management: registration, lookup, update, role and deletion."""
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text, first_error, validator

USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _actor():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


class UserService:
    """Business operations on user accounts."""

    def _exists(self, student_id):
        rows = db_manager.execute_query("SELECT 1 AS ok FROM user WHERE StudentId = ?", (student_id,))
        return bool(rows)

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        sid = clean_text(student_id)
        uname = clean_text(name)
        contact = clean_text(tel) or None
        error = first_error(
            validator.validate_student_id(sid),
            validator.validate_name(uname),
            validator.validate_password(password),
            validator.validate_tel(contact),
        )
        if error:
            return False, error
        try:
            if self._exists(sid):
                return False, f"Student ID '{sid}' is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, uname, encryptor.md5_hash(password), contact),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("REGISTER_USER", _actor(), f"registered user '{sid}'")
        return True, f"Registration successful! Welcome, {uname} (student ID: {sid})."

    def get_user_by_id(self, student_id):
        """Return the user record (without password) or None."""
        sid = clean_text(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        """Return all users (without password hashes)."""
        try:
            return db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update selected fields; None means 'leave unchanged'. Returns (bool, str)."""
        sid = clean_text(student_id)
        assignments, params = [], []
        if name is not None:
            uname = clean_text(name)
            error = validator.validate_name(uname)[1] if not validator.validate_name(uname)[0] else None
            if error:
                return False, error
            assignments.append("Name = ?")
            params.append(uname)
        if tel is not None:
            contact = clean_text(tel) or None
            ok, message = validator.validate_tel(contact)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(contact)
        if password is not None and password != "":
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were provided."
        try:
            if not self._exists(sid):
                return False, f"User '{sid}' not found."
            assignments.append("UpdateTime = CURRENT_TIMESTAMP")
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                tuple(params) + (sid,),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("UPDATE_USER", _actor(), f"updated user '{sid}' fields={len(assignments) - 1}")
        return True, f"User '{sid}' updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator rights. Returns (bool, str)."""
        sid = clean_text(student_id)
        current = auth_service.current_user
        if current is not None and current["StudentId"] == sid and not is_admin:
            return False, "You cannot remove your own administrator rights."
        try:
            if not self._exists(sid):
                return False, f"User '{sid}' not found."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DatabaseError as exc:
            return False, str(exc)
        role = "administrator" if is_admin else "regular user"
        log_operation("SET_ROLE", _actor(), f"user '{sid}' role set to {role}")
        return True, f"User '{sid}' is now a {role}."

    def delete_user(self, student_id):
        """Delete a user with no active loans or reservations. Returns (bool, str)."""
        sid = clean_text(student_id)
        current = auth_service.current_user
        if current is not None and current["StudentId"] == sid:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                exists = conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if exists is None:
                    return False, f"User '{sid}' not found."
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                ).fetchone()["c"]
                if active:
                    return False, "This user has active loans or reservations. Resolve them before deleting the account."
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("DELETE_USER", _actor(), f"deleted user '{sid}'")
        return True, f"User '{sid}' deleted successfully."


user_service = UserService()
