"""User account management (registration, CRUD, privilege control)."""
from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD
from services.auth_service import auth_service
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.errors import BusinessError, DatabaseError
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import clean_text, validator


class UserService:
    def get_user_by_id(self, student_id):
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?",
                                        (clean_text(student_id),))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")

    def _admin_count(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS n FROM user WHERE IsAdmin = 1")
        return rows[0]["n"] if rows else 0

    def create_user(self, student_id, name, password, tel=None, is_admin=0, password_is_hash=False):
        """Validate and insert a user. Passwords are stored as MD5 hashes."""
        sid = clean_text(student_id)
        nm = clean_text(name)
        tel_text = clean_text(tel)
        checks = [validator.validate_student_id(sid), validator.validate_name(nm)]
        if password_is_hash:
            if not validator.is_md5_hash(password):
                checks.append((False, "Stored password hash is invalid."))
        else:
            checks.append(validator.validate_password(password))
        if tel_text:
            checks.append(validator.validate_tel(tel_text))
        for ok, err in checks:
            if not ok:
                return False, err
        admin_flag = 1 if is_admin else 0
        stored = password if password_is_hash else encryptor.md5_hash(password)
        try:
            if self.get_user_by_id(sid) is not None:
                return False, f"Student ID '{sid}' already exists."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, nm, stored, admin_flag, tel_text or None),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("USER_CREATE", auth_service.current_actor(),
                      f"created user {sid} (administrator={admin_flag})")
        return True, f"User '{nm}' (Student ID: {sid}) registered successfully."

    def register_user(self, student_id, name, password, tel=None):
        """Self-registration: always creates a regular user."""
        return self.create_user(student_id, name, password, tel, is_admin=0)

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. Blank values keep the current value."""
        sid = clean_text(student_id)
        try:
            if self.get_user_by_id(sid) is None:
                return False, "User not found."
        except DatabaseError as exc:
            return False, str(exc)
        updates = {}
        nm = clean_text(name)
        if nm:
            ok, err = validator.validate_name(nm)
            if not ok:
                return False, err
            updates["Name"] = nm
        if password:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            updates["Password"] = encryptor.md5_hash(password)
        tel_text = clean_text(tel)
        if tel_text:
            ok, err = validator.validate_tel(tel_text)
            if not ok:
                return False, err
            updates["tel"] = tel_text
        if not updates:
            return False, "No changes were specified."
        assignments = ", ".join(f"{column} = ?" for column in updates)
        params = tuple(updates.values()) + (sid,)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                params,
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("USER_UPDATE", auth_service.current_actor(),
                      f"updated user {sid}: fields={', '.join(updates)}")
        return True, f"User {sid} updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Change a user's privilege level (administrator or regular user)."""
        sid = clean_text(student_id)
        try:
            user = self.get_user_by_id(sid)
            if user is None:
                return False, "User not found."
            if not is_admin and user["IsAdmin"] and self._admin_count() <= 1:
                return False, "Cannot remove administrator privileges from the last administrator."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DatabaseError as exc:
            return False, str(exc)
        role = "administrator" if is_admin else "regular user"
        log_operation("USER_ROLE", auth_service.current_actor(), f"set {sid} to {role}")
        return True, f"User {sid} is now a {role}."

    def delete_user(self, student_id):
        """Delete a user. Blocked while the user has active loans or reservations."""
        sid = clean_text(student_id)
        try:
            with db_manager.transaction() as tx:
                rows = tx.query("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    raise BusinessError("User not found.")
                if rows[0]["IsAdmin"] and self._admin_count() <= 1:
                    raise BusinessError("Cannot delete the last administrator account.")
                busy = tx.query(
                    "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )[0]["n"]
                if busy:
                    raise BusinessError("This user still has active loans or reservations. "
                                        "Return the books and cancel the reservations first.")
                tx.update("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                tx.update("DELETE FROM user WHERE StudentId = ?", (sid,))
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("USER_DELETE", auth_service.current_actor(), f"deleted user {sid}")
        return True, f"User {sid} has been deleted."

    def ensure_default_admin(self):
        """Create (or promote) the default administrator when no administrator exists.
        Returns True when an administrator was created or promoted."""
        try:
            if self._admin_count() > 0:
                return False
            existing = self.get_user_by_id(DEFAULT_ADMIN_ID)
            if existing is not None:
                db_manager.execute_update("UPDATE user SET IsAdmin = 1 WHERE StudentId = ?",
                                          (DEFAULT_ADMIN_ID,))
                log_system_event("ADMIN_INIT", f"promoted existing user {DEFAULT_ADMIN_ID}")
                return True
            ok, message = self.create_user(DEFAULT_ADMIN_ID, "Administrator",
                                           DEFAULT_ADMIN_PASSWORD, None, is_admin=1)
            log_system_event("ADMIN_INIT", message)
            return ok
        except DatabaseError as exc:
            log_error("ADMIN_INIT", str(exc))
            return False


user_service = UserService()
