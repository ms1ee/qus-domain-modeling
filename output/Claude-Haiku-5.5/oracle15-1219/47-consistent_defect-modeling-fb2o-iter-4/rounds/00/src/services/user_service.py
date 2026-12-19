"""User management: registration, CRUD and role (permission) settings."""
from models.entities import User
from utils.database import BusinessError, DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        sid = str(student_id).strip()
        ok, error = validator.validate_name(name)
        if not ok:
            return False, error
        name_text = str(name).strip()
        ok, error = validator.validate_password(password)
        if not ok:
            return False, error
        tel_value = None
        if tel is not None and str(tel).strip():
            ok, error = validator.validate_tel(tel)
            if not ok:
                return False, error
            tel_value = str(tel).strip()
        try:
            if self.get_user_by_id(sid) is not None:
                return False, "This student ID is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, name_text, encryptor.md5_hash(password), tel_value),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("REGISTER", sid, f"user registered: name={name_text}")
        return True, f"Registration successful! Welcome, {name_text}. Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        """Return a User or None."""
        if student_id is None:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?",
                                            (str(student_id).strip(),))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(r) for r in rows]

    def count_users(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")
            return int(rows[0]["c"])
        except DatabaseError:
            return 0

    def update_user(self, student_id, name=None, password=None, tel=None, operator="system"):
        """Update a user's name, password and/or contact. Returns (bool, str)."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        assignments, params, changed = [], [], []
        if name is not None and str(name).strip():
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(str(name).strip())
            changed.append("name")
        if password:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if tel is not None and str(tel).strip():
            ok, error = validator.validate_tel(tel)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(str(tel).strip())
            changed.append("tel")
        if not assignments:
            return False, "No changes were provided."
        params.append(user.studentId)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("UPDATE_USER", operator, f"updated user {user.studentId}: {', '.join(changed)}")
        return True, "User information updated successfully."

    def delete_user(self, student_id, operator="system"):
        """Delete a user. Refused while the user has active loans or reservations."""
        sid = str(student_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise BusinessError("User not found.")
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)", (sid,)).fetchone()["c"]
                if active:
                    raise BusinessError("This user still has active loans or reservations and cannot be deleted.")
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("DELETE_USER", operator, f"deleted user {sid}")
        return True, "User deleted successfully."

    def set_admin_flag(self, student_id, is_admin, operator="system"):
        """Grant or revoke administrator privileges. Returns (bool, str)."""
        sid = str(student_id or "").strip()
        if sid == operator:
            return False, "You cannot change your own role."
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            db_manager.execute_update("UPDATE user SET IsAdmin = ? WHERE StudentId = ?",
                                      (1 if is_admin else 0, sid))
        except DatabaseError as exc:
            return False, str(exc)
        role = "an administrator" if is_admin else "a regular user"
        log_operation("SET_ROLE", operator, f"user {sid} is now {role}")
        return True, f"User {sid} is now {role}."

    def ensure_default_admin(self):
        """Create the default administrator if no administrator exists. Returns True if created."""
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
            if int(rows[0]["c"]) > 0:
                return False
            db_manager.execute_update(
                "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin) VALUES (?, ?, ?, 1)",
                (DEFAULT_ADMIN_ID, "System Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)))
            db_manager.execute_update("UPDATE user SET IsAdmin = 1 WHERE StudentId = ?",
                                      (DEFAULT_ADMIN_ID,))
        except DatabaseError as exc:
            log_error("INIT_ADMIN", str(exc))
            return False
        log_operation("SYSTEM_INIT", "system", "default administrator ensured")
        return True


user_service = UserService()
