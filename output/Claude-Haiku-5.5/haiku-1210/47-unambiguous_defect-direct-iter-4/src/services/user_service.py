"""User account management: registration, lookup, update and removal."""
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.errors import BusinessError, DatabaseError
from utils.logger import log_operation
from utils.validators import validator

USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


class UserService:
    """Creates, reads, updates and deletes user accounts."""

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        sid = validator.clean(student_id)
        uname = validator.clean(name)
        contact = validator.clean(tel)
        for ok, message in (
            validator.validate_student_id(sid),
            validator.validate_name(uname),
            validator.validate_password(password),
            validator.validate_contact(contact),
        ):
            if not ok:
                return False, message
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, uname, encryptor.md5_hash(password), contact or None),
            )
        except DatabaseError:
            return False, "Registration failed due to a database error. Please try again."
        log_operation("REGISTER", sid, f"New user registered (name={uname})")
        return True, f"Registration successful! Welcome, {uname} (Student ID: {sid})."

    def import_user_record(self, student_id, name, password_hash, is_admin, tel):
        """Insert a pre-validated user record whose password is already hashed."""
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (student_id, name, password_hash, 1 if is_admin else 0, tel or None),
            )
        except DatabaseError:
            return False, f"Could not import user {student_id}."
        log_operation("IMPORT_USER", "admin", f"Imported user {student_id}")
        return True, f"Imported user {student_id}."

    def get_user_by_id(self, student_id):
        """Return the user record (without password) or None."""
        sid = validator.clean(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query(
                f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_user_for_login(self, student_id):
        """Return the user record including the hashed password (for authentication only)."""
        sid = validator.clean(student_id)
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?",
                (sid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        """Return all users ordered by student ID (without passwords)."""
        try:
            return db_manager.execute_query(
                f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def count_users(self) -> int:
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"])
        except DatabaseError:
            return 0

    def count_admins(self) -> int:
        try:
            return int(db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"])
        except DatabaseError:
            return 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update selected fields; None means unchanged. Returns (success, message)."""
        sid = validator.clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, f"User '{sid}' was not found."
        updates, params = [], []
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            updates.append("Name = ?")
            params.append(validator.clean(name))
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            updates.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, message = validator.validate_contact(tel)
            if not ok:
                return False, message
            updates.append("tel = ?")
            params.append(validator.clean(tel) or None)
        if not updates:
            return False, "No changes were provided."
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(updates)}, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE StudentId = ?", params)
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("UPDATE_USER", "admin", f"Updated user {sid}")
        return True, f"User '{sid}' updated successfully."

    def set_user_role(self, student_id, is_admin: bool):
        """Grant or revoke administrator rights. Returns (success, message)."""
        sid = validator.clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, f"User '{sid}' was not found."
        target = 1 if is_admin else 0
        if int(user["IsAdmin"]) == target:
            role = "administrator" if is_admin else "regular user"
            return False, f"User '{sid}' is already a {role}."
        if target == 0 and self.count_admins() <= 1:
            return False, "At least one administrator must remain in the system."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (target, sid))
        except DatabaseError:
            return False, "Role change failed due to a database error."
        role = "administrator" if is_admin else "regular user"
        log_operation("SET_ROLE", "admin", f"User {sid} is now {role}")
        return True, f"User '{sid}' is now a {role}."

    def delete_user(self, student_id):
        """Delete a user who has no active loans or reservations. Returns (success, message)."""
        sid = validator.clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, f"User '{sid}' was not found."
        try:
            with db_manager.transaction() as conn:
                loans = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,)).fetchone()["c"]
                if loans:
                    raise BusinessError("This user still has books on loan. Ask them to return them first.")
                reservations = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookingState > 0",
                    (sid,)).fetchone()["c"]
                if reservations:
                    raise BusinessError("This user has active reservations. Cancel them first.")
                if int(user["IsAdmin"]) == 1 and self.count_admins() <= 1:
                    raise BusinessError("The last administrator cannot be deleted.")
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("DELETE_USER", "admin", f"Deleted user {sid}")
        return True, f"User '{sid}' has been deleted."


user_service = UserService()
