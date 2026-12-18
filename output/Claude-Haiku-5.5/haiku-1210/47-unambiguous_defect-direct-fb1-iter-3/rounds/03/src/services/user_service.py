"""User account management service."""
from utils.database import db_manager, fetch_all
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again."
_USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"
_USER_COLUMNS_WITH_PASSWORD = "StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime"


class UserService:
    @staticmethod
    def _norm(value):
        return "" if value is None else str(value).strip()

    def get_user_by_id(self, student_id):
        """Return the user record (including the stored MD5 password hash) or None."""
        sid = self._norm(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query(
            f"SELECT {_USER_COLUMNS_WITH_PASSWORD} FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def get_credentials(self, student_id):
        """Return the stored row including the password hash (for authentication only)."""
        sid = self._norm(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?",
            (sid,))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(f"SELECT {_USER_COLUMNS} FROM user ORDER BY StudentId")

    def create_user(self, student_id, name, password, tel=None, is_admin=False,
                    password_is_hash=False):
        sid = self._norm(student_id)
        name_v = self._norm(name)
        tel_v = self._norm(tel) or None

        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_name(name_v)
        if not ok:
            return False, err
        ok, err = validator.validate_tel(tel_v)
        if not ok:
            return False, err
        if password_is_hash:
            pw_hash = str(password)
        else:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            pw_hash = encryptor.md5_hash(password)

        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."

        ok = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
            (sid, name_v, pw_hash, 1 if is_admin else 0, tel_v))
        if not ok:
            return False, "Could not save the user. Please try again."
        log_operation("user created", sid, f"name={name_v}, admin={bool(is_admin)}")
        return True, f"User '{name_v}' registered successfully with student ID {sid}."

    def register_user(self, student_id, name, password, tel=None):
        """Self-registration for a regular (non-admin) user."""
        ok, msg = self.create_user(student_id, name, password, tel, is_admin=False)
        if ok:
            return True, f"Registration successful! Welcome, {self._norm(name)}. Your student ID is {self._norm(student_id)}."
        return False, msg

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = self._norm(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            assignments.append("Name = ?")
            params.append(self._norm(name))
        if password is not None:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, err = validator.validate_tel(tel)
            if not ok:
                return False, err
            assignments.append("tel = ?")
            params.append(self._norm(tel) or None)
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        ok = db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
            tuple(params) + (sid,))
        if not ok:
            return False, DB_ERROR_MESSAGE
        log_operation("user updated", sid, f"fields={[a.split(' ')[0] for a in assignments[:-1]]}")
        return True, f"User '{sid}' updated successfully."

    def set_admin_role(self, student_id, is_admin):
        sid = self._norm(student_id)
        from utils.database import db_manager as dbm
        try:
            with dbm.transaction() as conn:
                rows = fetch_all(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    return False, "User not found."
                if not is_admin and int(rows[0]["IsAdmin"] or 0) == 1:
                    count = fetch_all(conn, "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]
                    if count <= 1:
                        return False, "Cannot revoke administrator rights from the last administrator."
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, sid))
        except Exception as exc:
            log_error("set admin role", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("role changed", sid, f"admin={bool(is_admin)}")
        state = "granted" if is_admin else "revoked"
        return True, f"Administrator privileges {state} for '{sid}'."

    def delete_user(self, student_id):
        sid = self._norm(student_id)
        try:
            with db_manager.transaction() as conn:
                if not fetch_all(conn, "SELECT 1 FROM user WHERE StudentId = ?", (sid,)):
                    return False, "User not found."
                active = fetch_all(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)", (sid,))[0]["c"]
                if active:
                    return False, (f"User has {active} active loan(s) or reservation(s). "
                                   "They must be returned or cancelled first.")
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except Exception as exc:
            log_error("delete user", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("user deleted", sid, "account removed")
        return True, f"User '{sid}' deleted."


user_service = UserService()
