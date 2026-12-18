"""User account management service."""

from models.user import User
from services.errors import BusinessRuleError
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


def _clean_optional(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        """Register a new regular user. Returns (bool success, str message)."""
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
        clean_tel = _clean_optional(tel)

        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."

        rows = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime) "
            "VALUES (?, ?, ?, 0, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
            (sid, clean_name, encryptor.md5_hash(password), clean_tel),
        )
        if rows != 1:
            return False, "Registration failed because of a database error."
        log_operation("register", sid, "regular user account created")
        return True, f"Registration successful! Welcome, {clean_name}. Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        """Return the User with the given student ID, or None."""
        if student_id is None:
            return None
        rows = db_manager.execute_query(
            "SELECT * FROM user WHERE StudentId = ?", (str(student_id).strip(),)
        )
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM user")
        return int(rows[0]["total"]) if rows else 0

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update name, contact and/or password. None means unchanged; '' clears contact."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if tel is not None:
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(_clean_optional(tel))
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        rows = db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
            (*params, user.student_id),
        )
        if rows != 1:
            return False, "Update failed because of a database error."
        log_operation("update user", user.student_id, "user information modified")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator rights. Returns (bool, message)."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        rows = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (1 if is_admin else 0, user.student_id),
        )
        if rows != 1:
            return False, "Permission update failed because of a database error."
        role = "Administrator" if is_admin else "Regular User"
        log_operation("change permission", user.student_id, f"role set to {role}")
        return True, f"Permission of '{user.student_id}' changed to {role}."

    def delete_user(self, student_id):
        """Delete a user. Refused while the user still has unreturned books."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        sid = user.student_id
        try:
            with db_manager.transaction() as conn:
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                ).fetchone()["c"]
                if active > 0:
                    raise BusinessRuleError("Cannot delete this user: unreturned books are still on loan.")
                pending = conn.execute(
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid,),
                ).fetchall()
                for row in pending:
                    conn.execute(
                        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
                        "WHERE BookId = ?",
                        (row["BookId"],),
                    )
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except Exception as exc:  # sqlite3 errors and anything unexpected
            log_error("delete user", str(exc))
            return False, "Deletion failed because of a database error."
        log_operation("delete user", sid, "user account deleted")
        return True, f"User '{sid}' has been deleted."


user_service = UserService()
