"""User account management: registration, queries, updates and deletion."""

import sqlite3

from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

USER_PUBLIC_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        """Self-registration: always creates a regular (non-admin) account."""
        return self.create_user(student_id, name, password, tel, is_admin=0)

    def create_user(self, student_id, name, password, tel=None, is_admin=0):
        sid = str(student_id).strip() if student_id is not None else ""
        name_text = str(name).strip() if name is not None else ""
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message
        ok, message = validator.validate_name(name_text)
        if not ok:
            return False, message
        ok, message = validator.validate_password(password)
        if not ok:
            return False, message
        ok, message = validator.validate_tel(tel)
        if not ok:
            return False, message
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' already exists."
        tel_value = _clean(tel)
        flag = 1 if is_admin in (1, True, "1") else 0
        saved = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
            (sid, name_text, encryptor.md5_hash(password), flag, tel_value),
        )
        if not saved:
            return False, "Registration failed due to a database error."
        log_operation("user_register", sid, f"account created (administrator={flag})")
        role = "administrator" if flag else "regular user"
        return True, f"Registration successful. User {sid} ({role}) has been created."

    def get_user_by_id(self, student_id):
        sid = str(student_id).strip() if student_id is not None else ""
        if not sid:
            return None
        rows = db_manager.execute_query(
            f"SELECT {USER_PUBLIC_COLUMNS} FROM user WHERE StudentId = ?", (sid,)
        )
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(
            f"SELECT {USER_PUBLIC_COLUMNS} FROM user ORDER BY StudentId"
        )

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update selected fields. None means 'leave unchanged'; tel '' clears the contact."""
        sid = str(student_id).strip() if student_id is not None else ""
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments = []
        params = []
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(_clean(tel))
        if not assignments:
            return False, "No changes were supplied."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        saved = db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
        )
        if not saved:
            return False, "Update failed due to a database error."
        log_operation("user_update", sid, "user information modified")
        return True, f"User {sid} updated successfully."

    def set_user_role(self, student_id, is_admin, acting_student_id=None):
        sid = str(student_id).strip() if student_id is not None else ""
        target = self.get_user_by_id(sid)
        if target is None:
            return False, "User not found."
        new_flag = 1 if is_admin else 0
        current = int(target["IsAdmin"] or 0)
        if current == new_flag:
            return True, "The user already has that role. No change made."
        if acting_student_id is not None and str(acting_student_id) == sid and new_flag == 0:
            return False, "You cannot remove your own administrator role."
        try:
            if current == 1 and new_flag == 0:
                rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
                if rows and int(rows[0]["cnt"]) <= 1:
                    return False, "At least one administrator must remain in the system."
        except sqlite3.Error:
            return False, "Role change failed due to a database error."
        saved = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (new_flag, sid),
        )
        if not saved:
            return False, "Role change failed due to a database error."
        log_operation("user_role_change", acting_student_id or "system",
                      f"user {sid} administrator={new_flag}")
        return True, f"User {sid} is now {'an administrator' if new_flag else 'a regular user'}."

    def delete_user(self, student_id, acting_student_id=None):
        sid = str(student_id).strip() if student_id is not None else ""
        if not sid:
            return False, "Student ID cannot be empty."
        if acting_student_id is not None and str(acting_student_id) == sid:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    return False, "User not found."
                active = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                ).fetchone()["cnt"]
                if active:
                    return False, (f"Cannot delete: the user has {active} active loan(s) or "
                                   "reservation(s). Process the returns first.")
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except sqlite3.Error as exc:
            log_error("delete_user", str(exc))
            return False, "Deletion failed due to a database error."
        log_operation("user_delete", acting_student_id or "system", f"user {sid} deleted")
        return True, f"User {sid} has been deleted."


user_service = UserService()
