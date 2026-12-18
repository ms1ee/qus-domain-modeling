"""User account management: registration, queries, updates, roles and deletion."""
from services.common import current_actor, fetch_all, fetch_one, has_value, refresh_inventory
from utils.database import DB_ERRORS, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


class UserService:
    """Operations on the user table. Passwords are stored as MD5 hashes."""

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        ok, message = validator.validate_student_id(student_id)
        if not ok:
            return False, message
        ok, message = validator.validate_name(name)
        if not ok:
            return False, message
        ok, message = validator.validate_password(password)
        if not ok:
            return False, message
        if has_value(tel):
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
        sid = str(student_id).strip()
        full_name = str(name).strip()
        contact = str(tel).strip() if has_value(tel) else None
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is not None:
                    return False, f"Student ID {sid} is already registered."
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, full_name, encryptor.md5_hash(password), contact))
        except DB_ERRORS as exc:
            log_error("REGISTER", f"{exc}")
            return False, "Registration failed due to a database error."
        log_operation("REGISTER", sid, "new regular user registered")
        return True, f"Registration successful! Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        """Return the user record (including password hash) or None."""
        if not has_value(student_id):
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (str(student_id).strip(),))
        return rows[0] if rows else None

    def get_all_users(self):
        """Return all users without password hashes."""
        return db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId")

    def count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return int(rows[0]["c"]) if rows else 0

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update selected fields of a user. None or blank values keep the current value."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        sid = user["StudentId"]
        assignments, params = [], []
        if has_value(name):
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if has_value(tel):
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(str(tel).strip())
        if password not in (None, ""):
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were provided."
        sql = "UPDATE user SET " + ", ".join(assignments) + ", UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?"
        params.append(sid)
        if not db_manager.execute_update(sql, params):
            return False, "Update failed due to a database error."
        fields = [item.split(" =")[0] for item in assignments]
        log_operation("UPDATE_USER", current_actor(), f"user={sid} fields={','.join(fields)}")
        return True, f"User {sid} updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges. Returns (bool, message)."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if int(user["IsAdmin"] or 0) == target:
            return True, "No change: the user already has that role."
        if target == 0 and self.count_admins() <= 1:
            return False, "At least one administrator must remain in the system."
        if not db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (target, user["StudentId"])):
            return False, "Role update failed due to a database error."
        role = "an administrator" if target else "a regular user"
        log_operation("SET_ROLE", current_actor(), f"user={user['StudentId']} role={role}")
        return True, f"{user['StudentId']} is now {role}."

    def delete_user(self, student_id):
        """Delete a user. Refused while the user has unreturned books. Returns (bool, message)."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        sid = user["StudentId"]
        try:
            with db_manager.transaction() as conn:
                active = fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                                         "AND BorrowState = 1", (sid,))["c"]
                if active:
                    return False, f"User {sid} still has {active} unreturned book(s) and cannot be deleted."
                affected = fetch_all(conn, "SELECT DISTINCT BookId FROM user_book WHERE StudentId = ?", (sid,))
                removed = fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ?", (sid,))["c"]
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                for row in affected:
                    refresh_inventory(conn, row["BookId"])
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DB_ERRORS as exc:
            log_error("DELETE_USER", f"{exc}")
            return False, "Deletion failed due to a database error."
        log_operation("DELETE_USER", current_actor(), f"user={sid} records_removed={removed}")
        return True, f"User {sid} deleted along with {removed} circulation record(s)."


user_service = UserService()
