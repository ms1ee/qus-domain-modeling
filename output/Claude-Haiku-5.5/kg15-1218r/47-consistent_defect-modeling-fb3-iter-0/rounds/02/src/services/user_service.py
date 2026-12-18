"""User account management: registration, lookup, update, roles and deletion."""
from utils.database import db_manager, DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation, get_session_user
from utils.validators import validator, first_error


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def count_admins(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
            return int(rows[0]["cnt"])
        except DatabaseError:
            return 0

    def _insert_user(self, sid, name, password_hash, is_admin, tel, operator):
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, name, password_hash, is_admin, tel),
            )
        except DatabaseError:
            return False, "Could not save the user record. Please try again."
        role = "administrator" if is_admin else "regular user"
        log_operation("user_create", operator, f"Created {role} {sid}")
        return True, ""

    def register_user(self, student_id, name, password, tel=None):
        err = first_error([
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ])
        if err:
            return False, err
        sid = _clean(student_id)
        clean_name = _clean(name)
        if self.get_user_by_id(sid) is not None:
            return False, "This student ID is already registered."
        ok, msg = self._insert_user(sid, clean_name, encryptor.md5_hash(password), 0,
                                    _clean(tel) or None, sid)
        if not ok:
            return False, msg
        return True, f"Registration successful! Welcome, {clean_name}. Your student ID is {sid}."

    def import_user(self, student_id, name, password, tel=None, is_admin=0):
        """Insert a user from imported data. Passwords may be plaintext or MD5 hashes."""
        sid = _clean(student_id)
        password = "" if password is None else str(password)
        pw_is_hash = encryptor.is_md5_hash(password)
        checks = [
            validator.validate_student_id(sid),
            validator.validate_name(name),
            validator.validate_tel(tel),
        ]
        if not pw_is_hash:
            checks.append(validator.validate_password(password))
        err = first_error(checks)
        if err:
            return False, err
        if self.get_user_by_id(sid) is not None:
            return False, f"User {sid} already exists."
        pw_hash = password.lower() if pw_is_hash else encryptor.md5_hash(password)
        flag = 1 if str(is_admin).strip().lower() in ("1", "true", "yes", "y") else 0
        ok, msg = self._insert_user(sid, _clean(name), pw_hash, flag, _clean(tel) or None,
                                    get_session_user())
        return (True, f"User {sid} imported.") if ok else (False, msg)

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        checks, sets, params, changed = [], [], [], []
        if name is not None:
            checks.append(validator.validate_name(name))
            sets.append("Name = ?")
            params.append(_clean(name))
            changed.append("name")
        if password is not None:
            checks.append(validator.validate_password(password))
            sets.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if tel is not None:
            checks.append(validator.validate_tel(tel))
            sets.append("tel = ?")
            params.append(_clean(tel) or None)
            changed.append("contact")
        if not sets:
            return False, "No changes were specified."
        err = first_error(checks)
        if err:
            return False, err
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(sets)}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                tuple(params + [sid]),
            )
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("user_update", get_session_user(), f"Updated {', '.join(changed)} of user {sid}")
        return True, "User information updated successfully."

    def set_admin_role(self, student_id, is_admin):
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        new_flag = 1 if is_admin else 0
        if int(user["IsAdmin"] or 0) == new_flag:
            return True, "No change: the user already has that role."
        if new_flag == 0 and self.count_admins() <= 1:
            return False, "At least one administrator must remain in the system."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (new_flag, sid),
            )
        except DatabaseError:
            return False, "Permission change failed due to a database error."
        log_operation("user_role_change", get_session_user(), f"Set user {sid} admin={new_flag}")
        role = "an administrator" if new_flag else "a regular user"
        return True, f"User {sid} is now {role}."

    def delete_user(self, student_id):
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if int(user["IsAdmin"] or 0) == 1 and self.count_admins() <= 1:
            return False, "The last administrator cannot be deleted."
        try:
            active = db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                "AND (BorrowState = 1 OR BookingState > 0)",
                (sid,),
            )
            if int(active[0]["cnt"]) > 0:
                return False, "Cannot delete: the user has active loans or reservations. Return them first."
            with db_manager.transaction() as conn:
                db_manager.tx_update(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                db_manager.tx_update(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("user_delete", get_session_user(), f"Deleted user {sid}")
        return True, f"User {sid} has been deleted."


user_service = UserService()
