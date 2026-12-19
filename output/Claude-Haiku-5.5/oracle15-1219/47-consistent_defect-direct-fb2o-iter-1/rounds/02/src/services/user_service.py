"""User account management: registration, lookup, update, roles and deletion."""
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

PUBLIC_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        sid = validator.clean(student_id)
        name_value = validator.clean(name)
        contact = validator.clean(tel)
        for ok, msg in (validator.validate_student_id(sid),
                        validator.validate_name(name_value),
                        validator.validate_password(password)):
            if not ok:
                return False, msg
        if contact:
            ok, msg = validator.validate_contact(contact)
            if not ok:
                return False, msg
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is not None:
                    return False, f"Student ID '{sid}' is already registered."
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, name_value, encryptor.md5_hash(password), contact or None))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("REGISTER", sid, "regular user account created")
        return True, f"Registration successful! Welcome, {name_value}. Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        """Return the user record (without password) or None."""
        try:
            rows = db_manager.execute_query(
                f"SELECT {PUBLIC_COLUMNS} FROM user WHERE StudentId = ?", (validator.clean(student_id),))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query(f"SELECT {PUBLIC_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def count_users(self):
        return db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"]

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update selected fields. None or '' means 'keep the current value'."""
        sid = validator.clean(student_id)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        assignments, params, changed = [], [], []
        if validator.clean(name):
            new_name = validator.clean(name)
            ok, msg = validator.validate_name(new_name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(new_name)
            changed.append("name")
        if password:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if validator.clean(tel):
            contact = validator.clean(tel)
            ok, msg = validator.validate_contact(contact)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(contact)
            changed.append("contact")
        if not assignments:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    return False, "User not found."
                params.append(sid)
                conn.execute(f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("UPDATE_USER", auth_service.actor(), f"user {sid}: {', '.join(changed)} updated")
        return True, "User information updated successfully."

    def _admin_count(self, conn):
        return conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges."""
        sid = validator.clean(student_id)
        target = 1 if is_admin else 0
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    return False, "User not found."
                if row["IsAdmin"] == target:
                    return True, "No change: the user already has that role."
                if target == 0 and self._admin_count(conn) <= 1:
                    return False, "Cannot demote the last administrator."
                conn.execute("UPDATE user SET IsAdmin = ? WHERE StudentId = ?", (target, sid))
        except DatabaseError as exc:
            return False, str(exc)
        role = "an administrator" if target else "a regular user"
        log_operation("SET_ROLE", auth_service.actor(), f"user {sid} set to {role}")
        return True, f"User '{sid}' is now {role}."

    def delete_user(self, student_id):
        """Delete a user with no circulation records. Returns (bool, message)."""
        sid = validator.clean(student_id)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    return False, "User not found."
                if row["IsAdmin"] == 1 and self._admin_count(conn) <= 1:
                    return False, "Cannot delete the last administrator."
                records = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ?", (sid,)).fetchone()["c"]
                if records > 0:
                    return False, "Cannot delete: this user has circulation records (loans, reservations or history)."
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("DELETE_USER", auth_service.actor(), f"user {sid} deleted")
        return True, f"User '{sid}' has been deleted."


user_service = UserService()
