"""User account management: registration, lookup, update, deletion and roles."""
from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD
from models.user import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator


def _clean_optional(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class UserService:
    """Business logic for user accounts. Permission checks are made by the menus."""

    def register_user(self, student_id, name, password, tel=None):
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_name(name)
        if not ok:
            return False, error
        ok, error = validator.validate_password(password)
        if not ok:
            return False, error
        ok, error = validator.validate_contact(tel)
        if not ok:
            return False, error

        sid = str(student_id).strip()
        display_name = str(name).strip()
        contact = _clean_optional(tel)
        try:
            if self.get_user_by_id(sid) is not None:
                return False, f"Student ID '{sid}' is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, display_name, encryptor.md5_hash(password), contact),
            )
        except DatabaseError:
            return False, "Registration failed because of a database error. Please try again."
        log_operation("REGISTER", sid, f"Registered user '{display_name}'")
        return True, f"Registration successful! Welcome, {display_name}. Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        sid = str(student_id or "").strip()
        if not sid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")
        return int(rows[0]["c"]) if rows else 0

    def count_administrators(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return int(rows[0]["c"]) if rows else 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = str(student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments = []
        params = []
        if name is not None:
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if password is not None:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, error = validator.validate_contact(tel)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(_clean_optional(tel))
        if not assignments:
            return False, "No changes were provided."
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                tuple(params),
            )
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("UPDATE_USER", sid, f"Updated fields: {', '.join(a.split(' ')[0] for a in assignments)}")
        return True, f"User '{sid}' updated successfully."

    def delete_user(self, student_id):
        sid = str(student_id or "").strip()
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        try:
            if user.is_administrator and self.count_administrators() <= 1:
                return False, "Cannot delete the last administrator account."
            with db_manager.transaction() as conn:
                busy = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                ).fetchone()["c"]
                if busy:
                    return False, "This user still has active loans or reservations. Ask them to return books first."
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("DELETE_USER", sid, f"Deleted user '{user.name}'")
        return True, f"User '{sid}' has been deleted."

    def set_admin_flag(self, student_id, is_admin):
        flag = {True: 1, False: 0, 1: 1, 0: 0, "1": 1, "0": 0}.get(is_admin)
        if flag is None:
            return False, "Role must be 0 (regular user) or 1 (administrator)."
        sid = str(student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (flag, sid),
            )
        except DatabaseError:
            return False, "Role change failed because of a database error."
        role = "administrator" if flag == 1 else "regular user"
        log_operation("SET_ROLE", sid, f"Role set to {role}")
        return True, f"User '{sid}' is now a {role}."

    def ensure_default_admin(self):
        """Create the default administrator account if no administrator exists."""
        try:
            if self.count_administrators() > 0:
                return True
            existing = self.get_user_by_id(DEFAULT_ADMIN_ID)
            if existing is not None:
                db_manager.execute_update(
                    "UPDATE user SET IsAdmin = 1, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (DEFAULT_ADMIN_ID,),
                )
            else:
                db_manager.execute_update(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
            log_system_event("DEFAULT_ADMIN", f"Default administrator '{DEFAULT_ADMIN_ID}' ensured")
            return True
        except DatabaseError as exc:
            log_error("ensure_default_admin", str(exc))
            return False


user_service = UserService()
