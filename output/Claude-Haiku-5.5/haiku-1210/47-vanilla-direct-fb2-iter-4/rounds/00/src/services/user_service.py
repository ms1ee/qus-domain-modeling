"""User account management: registration, lookup, update, permissions and deletion."""
from services.auth_service import auth_service
from utils.database import db_manager, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


def _text(value):
    return "" if value is None else str(value).strip()


class UserService:
    @staticmethod
    def _clean_tel(tel):
        text = _text(tel)
        return text or None

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        sid = _text(student_id)
        nm = _text(name)
        for ok, error in (
            validator.validate_student_id(sid),
            validator.validate_name(nm),
            validator.validate_password(password),
        ):
            if not ok:
                return False, error
        tel_value = self._clean_tel(tel)
        if tel_value is not None:
            ok, error = validator.validate_tel(tel_value)
            if not ok:
                return False, error
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, f"Student ID '{sid}' is already registered."
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, nm, encryptor.md5_hash(password), tel_value),
                )
            log_operation("REGISTER_USER", auth_service.actor_id(), f"Registered student {sid}")
            return True, f"Registration successful! Welcome, {nm}. Your student ID is {sid}."
        except Exception as exc:
            log_error("REGISTER_USER", str(exc))
            return False, "Registration failed because of a database error."

    def get_user_by_id(self, student_id):
        """Return the user record as a dict, or None."""
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (_text(student_id),))
        return rows[0] if rows else None

    def get_all_users(self):
        """Return all user records ordered by student ID."""
        return db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update name, contact (empty string clears it) and/or password. Returns (bool, str)."""
        sid = _text(student_id)
        sets, params = [], []
        if name is not None:
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            sets.append("Name = ?")
            params.append(_text(name))
        if tel is not None:
            clean = self._clean_tel(tel)
            if clean is not None:
                ok, error = validator.validate_tel(clean)
                if not ok:
                    return False, error
            sets.append("tel = ?")
            params.append(clean)
        if password is not None:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            sets.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not sets:
            return False, "No changes were provided."
        sets.append("UpdateTime = CURRENT_TIMESTAMP")
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                    return False, "User not found."
                conn.execute(
                    f"UPDATE user SET {', '.join(sets)} WHERE StudentId = ?",
                    (*params, sid),
                )
            log_operation("UPDATE_USER", auth_service.actor_id(), f"Updated user {sid}")
            return True, "User information updated successfully."
        except Exception as exc:
            log_error("UPDATE_USER", str(exc))
            return False, "Update failed because of a database error."

    def set_admin_permission(self, student_id, is_admin):
        """Grant or revoke the administrator role. Returns (bool, str)."""
        sid = _text(student_id)
        flag = 1 if is_admin else 0
        current = auth_service.current_user
        if current is not None and str(current.get("StudentId")) == sid and not is_admin:
            return False, "You cannot remove your own administrator privilege."
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                    return False, "User not found."
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (flag, sid),
                )
            if current is not None and str(current.get("StudentId")) == sid:
                auth_service.refresh_current_user()
            role = "an administrator" if flag else "a regular user"
            log_operation("CHANGE_PERMISSION", auth_service.actor_id(), f"{sid} is now {role}")
            return True, f"Permission updated: {sid} is now {role}."
        except Exception as exc:
            log_error("CHANGE_PERMISSION", str(exc))
            return False, "Permission change failed because of a database error."

    def delete_user(self, student_id):
        """Delete a user. Users with active loans or reservations cannot be deleted."""
        sid = _text(student_id)
        current = auth_service.current_user
        if current is not None and str(current.get("StudentId")) == sid:
            return False, "You cannot delete the account you are currently logged in with."
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                    return False, "User not found."
                active = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )["cnt"]
                if active:
                    return False, "The user has active loans or reservations and cannot be deleted."
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
            log_operation("DELETE_USER", auth_service.actor_id(), f"Deleted user {sid}")
            return True, f"User {sid} has been deleted."
        except Exception as exc:
            log_error("DELETE_USER", str(exc))
            return False, "Deletion failed because of a database error."


user_service = UserService()
