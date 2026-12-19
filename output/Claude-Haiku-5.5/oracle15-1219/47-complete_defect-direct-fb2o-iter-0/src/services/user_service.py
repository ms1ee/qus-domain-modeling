"""User account management: registration, CRUD, roles and credential checks."""
import sqlite3

from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD
from models.user import User
from services.common import BusinessError, clean, current_operator, remove_from_queue
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again."


class UserService:
    def get_user_by_id(self, student_id):
        sid = clean(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(r) for r in rows]

    def count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return rows[0]["c"] if rows else 0

    def verify_credentials(self, student_id, password):
        """Return the User if the password matches its MD5 hash, otherwise None."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return None
        if user.password == encryptor.md5_hash(password or ""):
            return user
        return None

    def _validate_profile(self, student_id, name=None, password=None, tel=None):
        checks = [validator.validate_student_id(student_id)]
        if name is not None:
            checks.append(validator.validate_name(name))
        if password is not None:
            checks.append(validator.validate_password(password))
        if tel is not None:
            checks.append(validator.validate_tel(tel))
        for ok, msg in checks:
            if not ok:
                return msg
        return None

    def _create(self, student_id, name, password, tel, is_admin):
        sid = clean(student_id)
        nm = clean(name)
        tel_value = clean(tel) or None
        pwd = "" if password is None else str(password)
        error = self._validate_profile(sid, nm, pwd, tel_value)
        if error:
            return False, error
        if self.get_user_by_id(sid) is not None:
            return False, "This student ID is already registered."
        ok = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
            (sid, nm, encryptor.md5_hash(pwd), 1 if is_admin else 0, tel_value),
        )
        if not ok:
            return False, "The user could not be saved. Please try again."
        log_operation("USER_CREATE", current_operator(), f"student_id={sid} admin={bool(is_admin)}")
        return True, f"User '{nm}' ({sid}) registered successfully."

    def register_user(self, student_id, name, password, tel=None):
        return self._create(student_id, name, password, tel, False)

    def create_user_by_admin(self, student_id, name, password, tel=None, is_admin=False):
        return self._create(student_id, name, password, tel, is_admin)

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None and clean(name) != "":
            ok, msg = validator.validate_name(clean(name))
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(clean(name))
        if password is not None and str(password) != "":
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(str(password)))
        if tel is not None:
            tel_value = clean(tel)
            ok, msg = validator.validate_tel(tel_value)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(tel_value or None)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        sql = f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?"
        if not db_manager.execute_update(sql, tuple(params)):
            return False, DB_ERROR_MESSAGE
        log_operation("USER_UPDATE", current_operator(), f"student_id={sid}")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        if user.is_administrator == bool(is_admin):
            return True, "No change: the user already has this role."
        if user.is_administrator and self.count_admins() <= 1:
            return False, "Cannot remove the last administrator."
        ok = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (1 if is_admin else 0, user.student_id),
        )
        if not ok:
            return False, DB_ERROR_MESSAGE
        role = "administrator" if is_admin else "regular user"
        log_operation("USER_ROLE", current_operator(), f"student_id={user.student_id} role={role}")
        return True, f"User '{user.name}' is now a {role}."

    def delete_user(self, student_id):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        sid = user.student_id
        try:
            with db_manager.transaction() as tx:
                active = tx.one(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )["c"]
                if active:
                    raise BusinessError("This user still has borrowed books. They must return them first.")
                if user.is_administrator and tx.one("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")["c"] <= 1:
                    raise BusinessError("Cannot delete the last administrator.")
                reservations = tx.query(
                    "SELECT RecordId, BookId FROM user_book "
                    "WHERE StudentId = ? AND BorrowState = 0 AND BookingState > 0 ORDER BY RecordId",
                    (sid,),
                )
                for rec in reservations:
                    remove_from_queue(tx, rec["RecordId"], rec["BookId"])
                tx.update("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                tx.update("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("USER_DELETE", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("USER_DELETE", current_operator(), f"student_id={sid}")
        return True, f"User '{user.name}' ({sid}) and their circulation records were deleted."

    def ensure_default_admin(self):
        """Create the default administrator if no administrator exists. Returns True if created."""
        if self.count_admins() > 0:
            return False
        ok, _ = self._create(DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD, None, True)
        if ok:
            print(f"Default administrator created: ID '{DEFAULT_ADMIN_ID}'. Please change its password.")
        return ok


user_service = UserService()
