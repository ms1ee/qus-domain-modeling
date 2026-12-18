"""User account management: registration, lookup, update, permissions and deletion."""
import re

from utils.database import DatabaseError, db_manager, tx_query, tx_update
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

USER_COLUMNS = "StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime"
HASH_PATTERN = re.compile(r"^[0-9a-fA-F]{32}$")


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    def get_user_by_id(self, student_id):
        """Return the user record as a dict, or None. Raises DatabaseError on failure."""
        rows = db_manager.execute_query(
            f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (_clean(student_id),))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")

    def count_users(self):
        return db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")[0]["cnt"]

    def _resolve_password(self, password, allow_hash):
        """Return (ok, md5_hash, error). Plaintext is validated and hashed."""
        if allow_hash and password and HASH_PATTERN.match(password):
            return True, password.lower(), ""
        ok, error = validator.validate_password(password)
        if not ok:
            return False, None, error
        return True, encryptor.md5_hash(password), ""

    def _create(self, student_id, name, password, tel, is_admin, allow_hash=False):
        sid = _clean(student_id)
        uname = _clean(name)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        ok, error = validator.validate_name(uname)
        if not ok:
            return False, error
        ok, pwd_hash, error = self._resolve_password(password, allow_hash)
        if not ok:
            return False, error
        ok, error = validator.validate_contact(tel)
        if not ok:
            return False, error
        tel_value = _clean(tel) or None
        try:
            with db_manager.transaction() as conn:
                if tx_query(conn, "SELECT 1 AS x FROM user WHERE StudentId = ?", (sid,)):
                    return False, "This student ID is already registered."
                tx_update(conn,
                          "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                          (sid, uname, pwd_hash, int(is_admin), tel_value))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("create user", sid, f"account created (administrator={int(is_admin)})")
        return True, sid

    def register_user(self, student_id, name, password, tel=None):
        """Self-registration of a regular user. Returns (success, message)."""
        ok, result = self._create(student_id, name, password, tel, 0)
        if not ok:
            return False, result
        return True, (f"Registration successful! Welcome, {_clean(name)}. "
                      f"Your student ID is {result}.")

    def import_user(self, student_id, name, password, tel=None, is_admin=0):
        """Import a user record. The password may be plaintext or a 32-character MD5 hash."""
        ok, result = self._create(student_id, name, password, tel, 1 if is_admin else 0, allow_hash=True)
        if not ok:
            return False, result
        return True, f"User '{result}' imported."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None means keep the current value."""
        sid = _clean(student_id)
        try:
            if self.get_user_by_id(sid) is None:
                return False, "User not found."
        except DatabaseError as exc:
            return False, str(exc)
        assignments, params, changed = [], [], []
        if name is not None:
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(_clean(name))
            changed.append("name")
        if password is not None:
            ok, pwd_hash, error = self._resolve_password(password, allow_hash=False)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(pwd_hash)
            changed.append("password")
        if tel is not None:
            ok, error = validator.validate_contact(tel)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(_clean(tel) or None)
            changed.append("contact")
        if not assignments:
            return False, "No changes were specified."
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP "
                f"WHERE StudentId = ?", tuple(params))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("update user", sid, f"fields changed: {', '.join(changed)}")
        return True, f"User '{sid}' updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges. Returns (success, message)."""
        sid = _clean(student_id)
        target = 1 if is_admin else 0
        try:
            with db_manager.transaction() as conn:
                rows = tx_query(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    return False, "User not found."
                if target == 0 and int(rows[0]["IsAdmin"] or 0) == 1:
                    admins = tx_query(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")[0]["cnt"]
                    if admins <= 1:
                        return False, "Cannot remove administrator rights from the last administrator."
                tx_update(conn, "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                          (target, sid))
        except DatabaseError as exc:
            return False, str(exc)
        role = "an administrator" if target else "a regular user"
        log_operation("change permission", sid, f"role set to {role}")
        return True, f"User '{sid}' is now {role}."

    def delete_user(self, student_id):
        """Delete a user and their circulation records. Refused while books are on loan."""
        sid = _clean(student_id)
        try:
            with db_manager.transaction() as conn:
                if not tx_query(conn, "SELECT 1 AS x FROM user WHERE StudentId = ?", (sid,)):
                    return False, "User not found."
                loans = tx_query(conn,
                                 "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                                 (sid,))[0]["cnt"]
                if loans > 0:
                    return False, f"User '{sid}' still has {loans} book(s) on loan. Ask the user to return them first."
                reservations = tx_query(conn,
                                        "SELECT BookId, BookingState FROM user_book "
                                        "WHERE StudentId = ? AND BookingState > 0", (sid,))
                for res in reservations:
                    position = int(res["BookingState"])
                    tx_update(conn, "UPDATE book SET NumBookinged = NumBookinged - 1 "
                                    "WHERE BookId = ? AND NumBookinged > 0", (res["BookId"],))
                    tx_update(conn, "UPDATE user_book SET BookingState = BookingState - 1 "
                                    "WHERE BookId = ? AND BookingState > ?", (res["BookId"], position))
                tx_update(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                tx_update(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("delete user", sid, "user account deleted")
        return True, f"User '{sid}' has been deleted."


user_service = UserService()
