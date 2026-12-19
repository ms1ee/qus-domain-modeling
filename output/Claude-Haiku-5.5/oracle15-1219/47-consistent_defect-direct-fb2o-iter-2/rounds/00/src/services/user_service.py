"""User account management: registration, lookup, update, role changes and deletion."""

from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD
from models.entities import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import get_actor, log_error, log_operation, log_system_event
from utils.validators import validator


class UserService:
    @staticmethod
    def _clean_id(student_id):
        return str(student_id or "").strip()

    def get_user_by_id(self, student_id):
        sid = self._clean_id(student_id)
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
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS n FROM user")
        except DatabaseError:
            return 0
        return int(rows[0]["n"]) if rows else 0

    def has_circulation_records(self, student_id):
        try:
            rows = db_manager.execute_query(
                "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ?", (self._clean_id(student_id),)
            )
        except DatabaseError:
            return True  # fail safe: treat as having records
        return bool(rows and rows[0]["n"])

    def ensure_default_admin(self):
        """Create the default administrator when no administrator account exists."""
        try:
            rows = db_manager.execute_query("SELECT StudentId FROM user WHERE IsAdmin = 1 LIMIT 1")
            if rows:
                return False
            existing = self.get_user_by_id(DEFAULT_ADMIN_ID)
            if existing is None:
                db_manager.execute_update(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
            else:
                db_manager.execute_update(
                    "UPDATE user SET IsAdmin = 1, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (DEFAULT_ADMIN_ID,),
                )
        except DatabaseError as exc:
            log_error("default_admin", str(exc))
            return False
        log_system_event("default_admin", f"Default administrator '{DEFAULT_ADMIN_ID}' ensured")
        print(
            f"[INFO] No administrator found. Default administrator: ID '{DEFAULT_ADMIN_ID}', "
            f"password '{DEFAULT_ADMIN_PASSWORD}'. Please change this password."
        )
        return True

    def _validate_account(self, student_id, name, password, tel):
        checks = [
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
        ]
        if tel is not None and str(tel).strip():
            checks.append(validator.validate_contact(tel))
        for ok, message in checks:
            if not ok:
                return False, message
        return True, ""

    def admin_create_user(self, student_id, name, password, tel=None, is_admin=False):
        """Create an account with an explicit role (used by administrators and imports)."""
        ok, message = self._validate_account(student_id, name, password, tel)
        if not ok:
            return False, message
        sid = self._clean_id(student_id)
        clean_name = str(name).strip()
        tel_value = (str(tel).strip() if tel is not None else "") or None
        try:
            if self.get_user_by_id(sid) is not None:
                return False, f"Student ID '{sid}' is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, clean_name, encryptor.md5_hash(password), 1 if is_admin else 0, tel_value),
            )
        except DatabaseError as exc:
            return False, str(exc)
        role = "administrator" if is_admin else "regular user"
        log_operation("create_user", get_actor(), f"student_id={sid}, role={role}")
        return True, f"Account created for {clean_name} (Student ID: {sid}, role: {role})."

    def register_user(self, student_id, name, password, tel=None):
        """Self-registration: creates a regular user account."""
        ok, message = self.admin_create_user(student_id, name, password, tel, is_admin=False)
        if ok:
            return True, (
                f"Registration successful! Welcome, {str(name).strip()}. "
                f"Your student ID is {self._clean_id(student_id)}."
            )
        return False, message

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = self._clean_id(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            text = str(tel).strip()
            if text:
                ok, message = validator.validate_contact(text)
                if not ok:
                    return False, message
            assignments.append("tel = ?")
            params.append(text or None)
        if not assignments:
            return False, "No changes were provided."
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                params + [sid],
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("update_user", get_actor(), f"student_id={sid}, fields={len(assignments)}")
        return True, f"User {sid} updated successfully."

    def set_admin_role(self, student_id, is_admin):
        sid = self._clean_id(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("change_role", get_actor(), f"student_id={sid}, is_admin={bool(is_admin)}")
        role = "Administrator" if is_admin else "Regular User"
        return True, f"User {sid} is now a {role}."

    def delete_user(self, student_id):
        sid = self._clean_id(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        if self.has_circulation_records(sid):
            return False, "This user has circulation records and cannot be deleted."
        try:
            db_manager.execute_update("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("delete_user", get_actor(), f"student_id={sid}")
        return True, f"User {sid} deleted."


user_service = UserService()
