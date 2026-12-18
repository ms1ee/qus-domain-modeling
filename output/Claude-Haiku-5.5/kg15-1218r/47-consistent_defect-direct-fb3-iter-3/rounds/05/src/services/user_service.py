"""User account management: registration, lookup, update, role change and deletion."""
import sqlite3

from utils.database import BusinessRuleError, GENERIC_DB_ERROR, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


class UserService:
    """CRUD and permission operations for user accounts."""

    def get_user_by_id(self, student_id):
        if not student_id:
            return None
        rows = db_manager.execute_query(
            "SELECT * FROM user WHERE StudentId = ?", (str(student_id).strip(),)
        )
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
        )

    def count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")
        return rows[0]["total"] if rows else 0

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        student_id = "" if student_id is None else str(student_id).strip()
        name = "" if name is None else str(name).strip()
        tel = None if tel is None or str(tel).strip() == "" else str(tel).strip()

        for ok, msg in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ):
            if not ok:
                return False, msg

        if self.get_user_by_id(student_id) is not None:
            return False, f"Student ID {student_id} is already registered."

        ok = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (student_id, name, encryptor.md5_hash(password), tel),
        )
        if not ok:
            return False, GENERIC_DB_ERROR
        log_operation("REGISTER", student_id, f"name={name}")
        return True, f"Registration successful! Student ID: {student_id}, Name: {name}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None or '' leaves a field unchanged."""
        student_id = "" if student_id is None else str(student_id).strip()
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None and str(name).strip() != "":
            name = str(name).strip()
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(name)
        if password:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            tel = str(tel).strip() or None
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(tel)
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(student_id)
        ok = db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
        )
        if not ok:
            return False, GENERIC_DB_ERROR
        log_operation("UPDATE_USER", student_id, "fields=" + ",".join(
            a.split(" =")[0] for a in assignments if not a.startswith("UpdateTime")))
        return True, f"User {student_id} updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant (True) or revoke (False) administrator rights."""
        student_id = "" if student_id is None else str(student_id).strip()
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if int(user["IsAdmin"] or 0) == target:
            return True, f"User {student_id} already has this role."
        if target == 0 and self.count_admins() <= 1:
            return False, "Cannot revoke the last administrator account."
        ok = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (target, student_id),
        )
        if not ok:
            return False, GENERIC_DB_ERROR
        role = "administrator" if target else "regular user"
        log_operation("SET_ROLE", student_id, f"role={role}")
        return True, f"User {student_id} is now a {role}."

    def delete_user(self, student_id):
        """Delete a user and their history. Blocked while loans or reservations are active."""
        student_id = "" if student_id is None else str(student_id).strip()
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        if int(user["IsAdmin"] or 0) == 1 and self.count_admins() <= 1:
            return False, "Cannot delete the last administrator account."
        try:
            with db_manager.transaction() as conn:
                busy = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (student_id,),
                ).fetchone()["c"]
                if busy:
                    raise BusinessRuleError("This user still has active loans or reservations.")
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("DELETE_USER", str(exc))
            return False, GENERIC_DB_ERROR
        log_operation("DELETE_USER", student_id, "user and circulation history removed")
        return True, f"User {student_id} has been deleted."


user_service = UserService()
