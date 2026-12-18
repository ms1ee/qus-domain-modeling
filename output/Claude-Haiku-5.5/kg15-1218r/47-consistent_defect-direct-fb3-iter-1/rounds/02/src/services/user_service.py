"""User account management: registration, lookup, update, role change and deletion."""
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, tx_query, tx_update
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

PUBLIC_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _clean_optional(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class UserService:
    """CRUD operations on user accounts. Permission checks are performed by the menus."""

    def _insert_user(self, sid, name, password_hash, is_admin, tel):
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, name, password_hash, is_admin, tel),
            )
        except DatabaseError:
            return False, "Could not save the user. Please try again."
        log_operation("create_user", auth_service.current_actor(), f"student_id={sid}; admin={is_admin}")
        return True, f"User '{name}' (student ID: {sid}) saved successfully."

    def register_user(self, student_id, name, password, tel=None):
        """Register a new regular user. Returns (success, message)."""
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

        sid = str(student_id).strip()
        clean_name = str(name).strip()
        if self.get_user_by_id(sid) is not None:
            return False, "This student ID is already registered."
        ok, msg = self._insert_user(sid, clean_name, encryptor.md5_hash(password), 0, _clean_optional(tel))
        if ok:
            return True, f"Registration successful! Welcome, {clean_name}. Your student ID is {sid}."
        return ok, msg

    def add_user_record(self, student_id, name, password_hash, tel=None, is_admin=0):
        """Insert a user whose password is already MD5-hashed (used by data import)."""
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_name(name)
        if not ok:
            return False, msg
        sid = str(student_id).strip()
        if self.get_user_by_id(sid) is not None:
            return False, "Student ID already exists."
        return self._insert_user(sid, str(name).strip(), password_hash, 1 if is_admin else 0, _clean_optional(tel))

    def get_user_by_id(self, student_id):
        """Return the user record (without password) or None."""
        try:
            rows = db_manager.execute_query(
                f"SELECT {PUBLIC_COLUMNS} FROM user WHERE StudentId = ?", (str(student_id).strip(),)
            )
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        """Return all users (without passwords) ordered by student ID."""
        try:
            return db_manager.execute_query(f"SELECT {PUBLIC_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update selected fields of a user. None means unchanged; empty tel clears the contact."""
        sid = str(student_id).strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments = []
        params = []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if password is not None and str(password) != "":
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
            params.append(_clean_optional(tel))
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", params)
        except DatabaseError:
            return False, "Could not update the user. Please try again."
        log_operation("update_user", auth_service.current_actor(), f"student_id={sid}")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Set the privilege level of a user. Returns (success, message)."""
        sid = str(student_id).strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DatabaseError:
            return False, "Could not change the role. Please try again."
        log_operation("change_role", auth_service.current_actor(), f"student_id={sid}; admin={bool(is_admin)}")
        role = "an administrator" if is_admin else "a regular user"
        return True, f"User {sid} is now {role}."

    def delete_user(self, student_id):
        """Delete a user. Refused while the user has active loans or reservations."""
        sid = str(student_id).strip()
        try:
            with db_manager.transaction() as conn:
                if not tx_query(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, "User not found."
                active = tx_query(
                    conn,
                    "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )[0]["n"]
                if active:
                    return False, "This user has active loans or reservations and cannot be deleted."
                tx_update(conn, "DELETE FROM user_book WHERE StudentId = ? AND BorrowState = 0 AND BookingState = 0", (sid,))
                tx_update(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Could not delete the user. Please try again."
        log_operation("delete_user", auth_service.current_actor(), f"student_id={sid}")
        return True, f"User {sid} has been deleted."


user_service = UserService()
