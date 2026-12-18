"""User account service: registration, lookup, profile updates, roles and deletion."""
import sqlite3

from services.auth_service import auth_service
from utils.database import BusinessError, DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."
USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _norm(value):
    return "" if value is None else str(value).strip()


class UserService:
    def get_user_by_id(self, student_id):
        sid = _norm(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def _count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return int(rows[0]["c"]) if rows else 0

    def register_user(self, student_id, name, password, tel=None):
        sid = _norm(student_id)
        uname = _norm(name)
        contact = _norm(tel) or None
        for ok, msg in (
            validator.validate_student_id(sid),
            validator.validate_name(uname),
            validator.validate_password(password),
            validator.validate_tel(contact),
        ):
            if not ok:
                return False, msg
        try:
            if self.get_user_by_id(sid) is not None:
                return False, f"Student ID '{sid}' is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, uname, encryptor.md5_hash(password), contact),
            )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("USER_REGISTER", auth_service.actor_id(), f"registered student {sid}")
        return True, f"Registration successful! Welcome, {uname} (Student ID: {sid})."

    def update_user(self, student_id, name=None, tel=None, password=None):
        sid = _norm(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(_norm(name))
        if tel is not None:
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(_norm(tel) or None)
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
            )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("USER_UPDATE", auth_service.actor_id(), f"updated profile of student {sid}")
        return True, f"User {sid} updated successfully."

    def set_user_role(self, student_id, is_admin):
        sid = _norm(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        try:
            if not is_admin and int(user["IsAdmin"] or 0) == 1 and self._count_admins() <= 1:
                return False, "Cannot remove administrator rights from the last administrator."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        role = "administrator" if is_admin else "regular user"
        log_operation("USER_PERMISSION", auth_service.actor_id(), f"set {sid} to {role}")
        return True, f"Permission of {sid} changed to {role}."

    def delete_user(self, student_id):
        sid = _norm(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                active = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                ).fetchone()[0]
                if active:
                    raise BusinessError("This user has unreturned books or active reservations and cannot be deleted.")
                if int(user["IsAdmin"] or 0) == 1:
                    admins = conn.execute("SELECT COUNT(*) FROM user WHERE IsAdmin = 1").fetchone()[0]
                    if admins <= 1:
                        raise BusinessError("Cannot delete the last administrator account.")
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessError as exc:
            return False, str(exc)
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("USER_DELETE", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("USER_DELETE", auth_service.actor_id(), f"deleted student {sid}")
        return True, f"User {sid} deleted."


user_service = UserService()
