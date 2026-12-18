"""User account service: registration, lookup, maintenance and roles."""

from config.settings import DEFAULT_ADMIN
from models.user import User
from services.auth_service import auth_service
from services.errors import BusinessError
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation, log_system_event
from utils.validators import validator


def _operator():
    user = auth_service.current_user
    return user.student_id if user else None


class UserService:
    """Operations on user accounts. Permission checks are done by the menus."""

    def get_user_by_id(self, student_id):
        sid = (student_id or "").strip()
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def count_users(self) -> int:
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")
        return int(rows[0]["c"]) if rows else 0

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        for ok, msg in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
        ):
            if not ok:
                return False, msg
        if tel:
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
        sid = str(student_id).strip()
        clean_name = str(name).strip()
        if self.get_user_by_id(sid) is not None:
            return False, "This student ID is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, clean_name, encryptor.md5_hash(password), (tel or "").strip() or None),
            )
        except DatabaseError:
            return False, "Registration failed because of a database error."
        log_operation("REGISTER", sid, f"regular user '{clean_name}' registered")
        return True, "Registration successful! Your account has been saved. You can now log in."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None means 'keep current value'."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            text = str(tel).strip()
            if text:
                ok, msg = validator.validate_tel(text)
                if not ok:
                    return False, msg
            assignments.append("tel = ?")
            params.append(text or None)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(user.student_id)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                tuple(params),
            )
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("UPDATE_USER", _operator(), f"user {user.student_id} information modified")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin: bool):
        """Grant or revoke administrator rights."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        current = auth_service.current_user
        if current is not None and current.student_id == user.student_id and not is_admin:
            return False, "You cannot remove your own administrator rights."
        if user.admin == bool(is_admin):
            role = "an administrator" if is_admin else "a regular user"
            return False, f"User is already {role}."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, user.student_id),
            )
        except DatabaseError:
            return False, "Role change failed because of a database error."
        new_role = "administrator" if is_admin else "regular user"
        log_operation("SET_ROLE", _operator(), f"user {user.student_id} set to {new_role}")
        return True, f"User {user.student_id} is now a {new_role}."

    def delete_user(self, student_id):
        """Delete a user. Users with active loans or reservations cannot be deleted."""
        sid = (student_id or "").strip()
        current = auth_service.current_user
        if current is not None and current.student_id == sid:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    raise BusinessError("User not found.")
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book "
                    "WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                ).fetchone()["c"]
                if active:
                    raise BusinessError(
                        "This user has active loans or reservations. "
                        "They must return books and cancel reservations first."
                    )
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("DELETE_USER", _operator(), f"user {sid} deleted")
        return True, f"User {sid} has been deleted."

    def ensure_default_admin(self) -> bool:
        """Create the default administrator if no administrator exists. Returns True if created."""
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        if rows and int(rows[0]["c"]) > 0:
            return False
        sid = DEFAULT_ADMIN["student_id"]
        try:
            if self.get_user_by_id(sid) is not None:
                db_manager.execute_update("UPDATE user SET IsAdmin = 1 WHERE StudentId = ?", (sid,))
            else:
                db_manager.execute_update(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (sid, DEFAULT_ADMIN["name"], encryptor.md5_hash(DEFAULT_ADMIN["password"])),
                )
        except DatabaseError:
            return False
        log_system_event("DEFAULT_ADMIN", f"default administrator '{sid}' ensured")
        return True


user_service = UserService()
