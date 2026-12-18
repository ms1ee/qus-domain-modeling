"""User account management (CRUD, roles and passwords)."""
from models.entities import User
from utils.database import DB_ERRORS, db_manager, execute, fetch
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import to_text, validator


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        student_id = to_text(student_id)
        name = to_text(name)
        tel = to_text(tel) or None
        checks = (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        )
        for ok, msg in checks:
            if not ok:
                return False, msg
        if self.get_user_by_id(student_id) is not None:
            return False, f"Student ID '{student_id}' already exists."
        affected = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (student_id, name, encryptor.md5_hash(password), tel),
        )
        if affected != 1:
            return False, "Registration failed due to a database error. Please try again."
        log_operation("register_user", student_id, f"Registered user '{name}'")
        return True, f"Registration successful! Welcome, {name}. Your student ID is {student_id}."

    def get_user_by_id(self, student_id):
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (to_text(student_id),))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def admin_count(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return rows[0]["c"] if rows else 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = to_text(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        assignments = []
        params = []
        changed = []
        if name is not None:
            name = to_text(name)
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(name)
            changed.append("name")
        if password:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if tel is not None:
            tel = to_text(tel)
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(tel or None)
            changed.append("contact")
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        affected = db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", params
        )
        if affected != 1:
            return False, "Update failed due to a database error."
        from services.auth_service import auth_service

        log_operation("update_user", auth_service.current_user_id, f"Updated user '{sid}': {', '.join(changed)}")
        return True, "User information updated successfully."

    def set_admin_flag(self, student_id, is_admin):
        from services.auth_service import auth_service

        sid = to_text(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if not is_admin and auth_service.current_user_id == sid:
            return False, "You cannot remove your own administrator privileges while logged in."
        if user.is_admin_user == bool(is_admin):
            return True, f"'{sid}' already has the role '{user.role_name}'."
        if not is_admin and self.admin_count() <= 1:
            return False, "At least one administrator must remain in the system."
        affected = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (1 if is_admin else 0, sid),
        )
        if affected != 1:
            return False, "Role update failed due to a database error."
        target = "an administrator" if is_admin else "a regular user"
        log_operation("change_role", auth_service.current_user_id, f"User '{sid}' set to {target}")
        return True, f"'{sid}' is now {target}."

    def delete_user(self, student_id):
        from services.auth_service import auth_service

        sid = to_text(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if auth_service.current_user_id == sid:
            return False, "You cannot delete the account you are logged in with."
        if user.is_admin_user and self.admin_count() <= 1:
            return False, "Cannot delete the last administrator."

        def _tx(conn):
            active = fetch(
                conn,
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                (sid,),
            )[0]["c"]
            if active:
                return False, "Cannot delete: this user has active loans or reservations. Return books and cancel reservations first."
            execute(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
            execute(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
            return True, f"User '{sid}' has been deleted."

        try:
            ok, msg = db_manager.run_transaction(_tx)
        except DB_ERRORS as exc:
            log_error("delete_user", str(exc))
            return False, "Deletion failed due to a database error."
        if ok:
            log_operation("delete_user", auth_service.current_user_id, f"Deleted user '{sid}'")
        return ok, msg


user_service = UserService()
