"""User management service: registration, lookup, update, role and deletion."""
from models.user import User
from services.auth_service import auth_service, current_actor_id
from utils.database import db_manager, db_safe, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text, validator


def _admin_count(conn):
    return int(fetch_one(conn, "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")["c"])


class UserService:
    @db_safe((False, "Registration failed because of a database error."))
    def register_user(self, student_id, name, password, tel=None):
        student_id = clean_text(student_id)
        name = clean_text(name)
        tel = clean_text(tel) or None
        checks = [
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ]
        for valid, error in checks:
            if not valid:
                return False, error
        if self.get_user_by_id(student_id) is not None:
            return False, f"Student ID '{student_id}' is already registered."
        db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (student_id, name, encryptor.md5_hash(password), tel),
        )
        log_operation("register_user", current_actor_id(), f"registered student {student_id}")
        return True, f"Registration successful! Student ID: {student_id}, Name: {name}."

    @db_safe(None)
    def get_user_by_id(self, student_id):
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?",
                                        (clean_text(student_id),))
        return User.from_row(rows[0]) if rows else None

    @db_safe(None)
    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    @db_safe((False, "Update failed because of a database error."))
    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. Arguments left as None are kept unchanged."""
        student_id = clean_text(student_id)
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        new_name, new_password, new_tel = user.name, user.password, user.tel
        if clean_text(name):
            valid, error = validator.validate_name(name)
            if not valid:
                return False, error
            new_name = clean_text(name)
        if password:
            valid, error = validator.validate_password(password)
            if not valid:
                return False, error
            new_password = encryptor.md5_hash(password)
        if tel is not None:
            text = clean_text(tel)
            valid, error = validator.validate_tel(text)
            if not valid:
                return False, error
            new_tel = text or None
        db_manager.execute_update(
            "UPDATE user SET Name = ?, Password = ?, tel = ?, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE StudentId = ?",
            (new_name, new_password, new_tel, student_id),
        )
        if auth_service.current_user and auth_service.current_user.student_id == student_id:
            auth_service.refresh_current_user()
        log_operation("update_user", current_actor_id(), f"updated student {student_id}")
        return True, f"User {student_id} updated successfully."

    @db_safe((False, "Role change failed because of a database error."))
    def set_user_role(self, student_id, is_admin):
        student_id = clean_text(student_id)
        target = 1 if is_admin else 0
        with db_manager.transaction() as conn:
            row = fetch_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (student_id,))
            if row is None:
                return False, "User not found."
            if int(row["IsAdmin"] or 0) == target:
                return False, f"User {student_id} already has that role."
            if target == 0 and _admin_count(conn) <= 1:
                return False, "At least one administrator must remain in the system."
            conn.execute("UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                         (target, student_id))
        if auth_service.current_user and auth_service.current_user.student_id == student_id:
            auth_service.refresh_current_user()
        role = "an administrator" if target else "a regular user"
        log_operation("set_user_role", current_actor_id(), f"user {student_id} is now {role}")
        return True, f"User {student_id} is now {role}."

    @db_safe((False, "Deletion failed because of a database error."))
    def delete_user(self, student_id):
        student_id = clean_text(student_id)
        if auth_service.current_user and auth_service.current_user.student_id == student_id:
            return False, "You cannot delete the account you are logged in with."
        with db_manager.transaction() as conn:
            row = fetch_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (student_id,))
            if row is None:
                return False, "User not found."
            records = int(fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ?",
                                    (student_id,))["c"])
            if records > 0:
                return False, "This user has circulation records and cannot be deleted."
            if int(row["IsAdmin"] or 0) == 1 and _admin_count(conn) <= 1:
                return False, "At least one administrator must remain in the system."
            conn.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
        log_operation("delete_user", current_actor_id(), f"deleted user {student_id}")
        return True, f"User {student_id} has been deleted."


user_service = UserService()
