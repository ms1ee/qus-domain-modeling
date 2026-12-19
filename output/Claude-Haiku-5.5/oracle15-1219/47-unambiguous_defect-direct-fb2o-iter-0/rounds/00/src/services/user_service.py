"""User account management: registration, lookup, update, role changes and deletion."""
from utils.database import DB_ERRORS, db_manager, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import clean_text, first_error, validator


def _none_if_blank(value):
    text = clean_text(value)
    return text if text else None


class UserService:
    """Business operations on the user table."""

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        sid = clean_text(student_id)
        name_text = clean_text(name)
        error = first_error(
            validator.validate_student_id(sid),
            validator.validate_name(name_text),
            validator.validate_password(password),
            validator.validate_tel(tel),
        )
        if error:
            return False, error
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID {sid} is already registered."
        ok = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (sid, name_text, encryptor.md5_hash(password), _none_if_blank(tel)),
        )
        if not ok:
            return False, "Registration failed because of a database error. Please try again."
        log_operation("register", sid, f"Registered user '{name_text}'")
        return True, f"Registration successful! Welcome, {name_text} (Student ID: {sid})."

    def get_user_by_id(self, student_id):
        """Return the user row (including the stored hash) or None."""
        sid = clean_text(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def get_all_users(self):
        """Return all users without password hashes."""
        return db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
        )

    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")
        return int(rows[0]["cnt"]) if rows else 0

    def count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
        return int(rows[0]["cnt"]) if rows else 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None or blank values mean 'no change'."""
        sid = clean_text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if clean_text(name):
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(clean_text(name))
        if password:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if clean_text(tel):
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(clean_text(tel))
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        ok = db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", params
        )
        if not ok:
            return False, "Update failed because of a database error."
        log_operation("update_user", sid, "User information updated")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator rights. Returns (success, message)."""
        sid = clean_text(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        make_admin = bool(is_admin)
        if not make_admin and int(user["IsAdmin"] or 0) == 1 and self.count_admins() <= 1:
            return False, "Cannot demote the last administrator."
        ok = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (1 if make_admin else 0, sid),
        )
        if not ok:
            return False, "Role update failed because of a database error."
        role = "administrator" if make_admin else "regular user"
        log_operation("set_role", sid, f"Role changed to {role}")
        return True, f"User {sid} is now a {role}."

    def delete_user(self, student_id):
        """Delete a user and their history. Users with active loans or reservations cannot be deleted."""
        sid = clean_text(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if int(user["IsAdmin"] or 0) == 1 and self.count_admins() <= 1:
            return False, "Cannot delete the last administrator."
        try:
            with db_manager.transaction() as conn:
                active = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )
                if active["cnt"] > 0:
                    return False, "This user has active loans or reservations and cannot be deleted."
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DB_ERRORS as exc:
            log_error("delete_user", str(exc))
            return False, "Deletion failed because of a database error."
        log_operation("delete_user", sid, "User deleted")
        return True, f"User {sid} has been deleted."


user_service = UserService()
