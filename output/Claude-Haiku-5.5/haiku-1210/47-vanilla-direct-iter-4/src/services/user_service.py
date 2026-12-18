"""User account management: registration, queries, updates, roles and deletion."""
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, fetch_all, run
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text, validator

USER_FIELDS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


class UserService:
    """Provides CRUD operations on user accounts."""

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        sid = clean_text(student_id)
        uname = clean_text(name)
        phone = clean_text(tel)
        checks = [
            validator.validate_student_id(sid),
            validator.validate_name(uname),
            validator.validate_password(password),
        ]
        if phone:
            checks.append(validator.validate_tel(phone))
        for ok, msg in checks:
            if not ok:
                return False, msg
        try:
            if self.get_user_by_id(sid) is not None:
                return False, f"Student ID {sid} already exists."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, uname, encryptor.md5_hash(password), phone or None),
            )
        except DatabaseError:
            return False, "Registration failed due to a database error."
        log_operation("USER_REGISTER", sid, f"Registered user '{uname}'")
        return True, f"User '{uname}' ({sid}) registered successfully."

    def get_user_by_id(self, student_id):
        """Return the user record (without password) or None."""
        sid = clean_text(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query(f"SELECT {USER_FIELDS} FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        """Return all user records (without passwords)."""
        try:
            return db_manager.execute_query(f"SELECT {USER_FIELDS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def count_users(self):
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")[0]["cnt"]
        except DatabaseError:
            return 0

    def count_admins(self):
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")[0]["cnt"]
        except DatabaseError:
            return 0

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update name, contact or password of a user. Returns (success, message)."""
        sid = clean_text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params, changed = [], [], []
        if name is not None:
            value = clean_text(name)
            ok, msg = validator.validate_name(value)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(value)
            changed.append("name")
        if tel is not None:
            value = clean_text(tel)
            if value:
                ok, msg = validator.validate_tel(value)
                if not ok:
                    return False, msg
            assignments.append("tel = ?")
            params.append(value or None)
            changed.append("contact")
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if not assignments:
            return False, "Nothing to update."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
            )
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("USER_UPDATE", auth_service.current_operator(), f"Updated {', '.join(changed)} of user {sid}")
        return True, f"User {sid} updated successfully."

    def set_admin_flag(self, student_id, is_admin):
        """Grant or revoke administrator rights. Returns (success, message)."""
        sid = clean_text(student_id)
        target = self.get_user_by_id(sid)
        if target is None:
            return False, "User not found."
        flag = 1 if is_admin else 0
        currently_admin = int(target.get("IsAdmin") or 0) == 1
        if currently_admin == bool(flag):
            return True, f"User {sid} already has this role."
        if flag == 0:
            if auth_service.is_logged_in() and auth_service.current_user["StudentId"] == sid:
                return False, "You cannot remove your own administrator rights."
            if self.count_admins() <= 1:
                return False, "At least one administrator must remain in the system."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (flag, sid),
            )
        except DatabaseError:
            return False, "Role change failed due to a database error."
        role = "an administrator" if flag else "a regular user"
        log_operation("USER_ROLE_CHANGE", auth_service.current_operator(), f"User {sid} set to {role}")
        return True, f"User {sid} is now {role}."

    def delete_user(self, student_id):
        """Delete a user account. Returns (success, message)."""
        sid = clean_text(student_id)
        if not sid:
            return False, "Student ID cannot be empty."
        if auth_service.is_logged_in() and auth_service.current_user["StudentId"] == sid:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                rows = fetch_all(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    return False, "User not found."
                if int(rows[0]["IsAdmin"] or 0) == 1 and self.count_admins() <= 1:
                    return False, "The last administrator cannot be deleted."
                active = fetch_all(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )[0]["cnt"]
                if active:
                    return False, "This user still has borrowed books or reservations. Resolve them first."
                run(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                run(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("USER_DELETE", auth_service.current_operator(), f"Deleted user {sid}")
        return True, f"User {sid} has been deleted."


user_service = UserService()
