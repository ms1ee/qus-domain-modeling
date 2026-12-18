"""User account management: registration, CRUD, permissions."""
import sqlite3

from utils.database import DatabaseError, db_manager, fetch_dicts
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    def add_user(self, student_id, name, password, tel=None, is_admin=False, operator=None):
        for valid, error in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ):
            if not valid:
                return False, error
        sid = _clean(student_id)
        tel_value = _clean(tel) or None
        if self.get_user_by_id(sid):
            return False, "This student ID is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, _clean(name), encryptor.md5_hash(password), 1 if is_admin else 0, tel_value),
            )
        except DatabaseError:
            return False, "Account creation failed because of a database error."
        log_operation("user_create", operator or sid, f"created user {sid} (admin={bool(is_admin)})")
        return True, f"User '{_clean(name)}' ({sid}) created successfully."

    def register_user(self, student_id, name, password, tel=None):
        ok, message = self.add_user(student_id, name, password, tel, is_admin=False, operator=student_id)
        if ok:
            return True, "Registration successful! Your account is saved. You can now log in."
        return ok, message

    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query(
                f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (sid,)
            )
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def count_users(self):
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")[0]["cnt"]
        except DatabaseError:
            return 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        user = self.get_user_by_id(student_id)
        if not user:
            return False, "User not found."
        sid = user["StudentId"]
        assignments = []
        params = []
        if name is not None:
            valid, error = validator.validate_name(name)
            if not valid:
                return False, error
            assignments.append("Name = ?")
            params.append(_clean(name))
        if password is not None:
            valid, error = validator.validate_password(password)
            if not valid:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            valid, error = validator.validate_tel(tel)
            if not valid:
                return False, error
            assignments.append("tel = ?")
            params.append(_clean(tel) or None)
        if not assignments:
            return False, "Nothing to update."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
            )
        except DatabaseError:
            return False, "Update failed because of a database error."
        fields = [item.split(" ")[0] for item in assignments if not item.startswith("UpdateTime")]
        log_operation("user_update", sid, f"updated fields: {', '.join(fields)}")
        return True, "User information updated successfully."

    def set_permission(self, student_id, is_admin, operator_id=None):
        user = self.get_user_by_id(student_id)
        if not user:
            return False, "User not found."
        sid = user["StudentId"]
        if operator_id == sid and not is_admin:
            return False, "You cannot remove your own administrator privileges."
        if bool(int(user["IsAdmin"] or 0)) == bool(is_admin):
            return True, "No change needed; the permission is already set."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DatabaseError:
            return False, "Permission change failed because of a database error."
        role = "administrator" if is_admin else "regular user"
        log_operation("permission_change", operator_id or "system", f"{sid} set to {role}")
        return True, f"Permission for {sid} changed to {role}."

    def delete_user(self, student_id, operator_id=None):
        sid = _clean(student_id)
        if not sid:
            return False, "Student ID is required."
        if sid == operator_id:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                if not fetch_dicts(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    raise ValueError("User not found.")
                active = fetch_dicts(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )[0]["cnt"]
                if active:
                    raise ValueError(
                        f"User has {active} active loan(s) or reservation(s). Resolve them first."
                    )
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except ValueError as exc:
            return False, str(exc)
        except (DatabaseError, sqlite3.Error) as exc:
            log_error("user_delete", str(exc))
            return False, "Deletion failed because of a database error."
        log_operation("user_delete", operator_id or "system", f"deleted user {sid}")
        return True, f"User {sid} has been deleted."


user_service = UserService()
