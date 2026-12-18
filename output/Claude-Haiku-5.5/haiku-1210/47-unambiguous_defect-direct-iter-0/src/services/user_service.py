"""User account management: registration, lookup and administration."""
from utils.database import db_manager, DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation, log_system_event
from utils.validators import validator
from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD, DEFAULT_ADMIN_NAME


def _operator_id():
    """Return the logged-in user's ID, or SYSTEM when nobody is logged in."""
    from services.auth_service import auth_service  # lazy import avoids a circular dependency
    user = auth_service.current_user
    return user["StudentId"] if user else "SYSTEM"


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    """CRUD operations on user accounts."""

    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")

    def register_user(self, student_id, name, password, tel=None):
        """Self-registration: always creates a regular user."""
        return self._create_user(student_id, name, password, tel, 0)

    def create_user_by_admin(self, student_id, name, password, tel=None, is_admin=0):
        """Administrator-initiated account creation (optionally as administrator)."""
        return self._create_user(student_id, name, password, tel, 1 if is_admin else 0)

    def _create_user(self, student_id, name, password, tel, is_admin):
        sid = _clean(student_id)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message
        ok, message = validator.validate_name(name)
        if not ok:
            return False, message
        ok, message = validator.validate_password(password)
        if not ok:
            return False, message
        ok, message = validator.validate_contact(tel)
        if not ok:
            return False, message

        clean_name = _clean(name)
        contact = _clean(tel) or None
        hashed = encryptor.md5_hash(password)
        try:
            with db_manager.transaction() as tx:
                if tx.query("SELECT 1 AS found FROM user WHERE StudentId = ?", (sid,)):
                    return False, "This student ID is already registered."
                tx.update(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    (sid, clean_name, hashed, is_admin, contact),
                )
        except DatabaseError:
            return False, "Could not save the user because of a database error. Please try again."

        role = "administrator" if is_admin else "regular user"
        log_operation("CREATE_USER", _operator_id(), f"student_id={sid}, role={role}")
        return True, f"Registration successful! {clean_name} ({sid}) has been registered as a {role}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None means 'leave unchanged'."""
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(_clean(name))
        if password is not None and password != "":
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, message = validator.validate_contact(tel)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(_clean(tel) or None)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        affected = db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
        )
        if affected <= 0:
            return False, "Update failed. Please try again."
        log_operation("UPDATE_USER", _operator_id(), f"student_id={sid}")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Change a user's privilege level. The last administrator cannot be demoted."""
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if int(user["IsAdmin"] or 0) == target:
            current = "an administrator" if target else "a regular user"
            return False, f"User {sid} is already {current}."
        try:
            with db_manager.transaction() as tx:
                if target == 0:
                    admins = tx.query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]
                    if admins <= 1:
                        return False, "Cannot demote the last administrator."
                tx.update(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (target, sid),
                )
        except DatabaseError:
            return False, "Role change failed because of a database error."
        new_role = "administrator" if target else "regular user"
        log_operation("CHANGE_ROLE", _operator_id(), f"student_id={sid}, new_role={new_role}")
        return True, f"User {sid} is now a {new_role}."

    def delete_user(self, student_id):
        """Delete a user. Refused if the user has active loans or reservations."""
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if sid == _operator_id():
            return False, "You cannot delete the account you are currently logged in with."
        blocked = None
        try:
            with db_manager.transaction() as tx:
                active = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )[0]["c"]
                if active > 0:
                    blocked = "User has active loans or reservations. Return books and cancel reservations first."
                elif int(user["IsAdmin"] or 0) == 1:
                    admins = tx.query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]
                    if admins <= 1:
                        blocked = "Cannot delete the last administrator."
                if blocked is None:
                    tx.update("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                    tx.update("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        if blocked:
            return False, blocked
        log_operation("DELETE_USER", _operator_id(), f"student_id={sid}")
        return True, f"User {sid} has been deleted, along with their circulation history."

    def ensure_default_admin(self):
        """Create the bootstrap administrator if no administrator exists. Returns True if created."""
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        if rows and rows[0]["c"] == 0:
            ok, _ = self._create_user(DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD, None, 1)
            if ok:
                log_system_event("DEFAULT_ADMIN", f"Created default administrator {DEFAULT_ADMIN_ID}")
            return ok
        return False


user_service = UserService()
