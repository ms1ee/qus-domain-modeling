"""User account management service."""
from utils.database import DB_ERRORS, db_manager, fetch_all, fetch_one, scalar
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _public(row):
    return {key: value for key, value in row.items() if key != "Password"}


class UserService:
    def get_user_credentials(self, student_id):
        """Return the raw user row including the password hash (internal use)."""
        sid = _clean(student_id)
        if sid is None:
            return None
        try:
            with db_manager.connection() as conn:
                return fetch_one(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DB_ERRORS as exc:
            log_error("GET_USER", str(exc))
            return None

    def get_user_by_id(self, student_id):
        """Return user information without the password hash, or None."""
        row = self.get_user_credentials(student_id)
        return _public(row) if row is not None else None

    def get_all_users(self):
        try:
            with db_manager.connection() as conn:
                return fetch_all(
                    conn,
                    "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime "
                    "FROM user ORDER BY StudentId",
                )
        except DB_ERRORS as exc:
            log_error("LIST_USERS", str(exc))
            return []

    def register_user(self, student_id, name, password, tel=None):
        sid = _clean(student_id) or ""
        uname = _clean(name) or ""
        contact = _clean(tel)

        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_name(uname)
        if not ok:
            return False, err
        ok, err = validator.validate_password(password)
        if not ok:
            return False, err
        if contact is not None:
            ok, err = validator.validate_tel(contact)
            if not ok:
                return False, err

        if self.get_user_credentials(sid) is not None:
            return False, "This student ID is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, uname, encryptor.md5_hash(password), contact),
            )
        except DB_ERRORS:
            return False, "Registration failed due to a database error. Please try again."
        log_operation("REGISTER", sid, f"name={uname}")
        return True, f"Registration successful. Your student ID is {sid}; you can now log in."

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = _clean(student_id) or ""
        if self.get_user_credentials(sid) is None:
            return False, "User not found."
        updates = []
        params = []
        new_name = _clean(name)
        if new_name is not None:
            ok, err = validator.validate_name(new_name)
            if not ok:
                return False, err
            updates.append("Name = ?")
            params.append(new_name)
        new_password = None if password is None or str(password) == "" else str(password)
        if new_password is not None:
            ok, err = validator.validate_password(new_password)
            if not ok:
                return False, err
            updates.append("Password = ?")
            params.append(encryptor.md5_hash(new_password))
        new_tel = _clean(tel)
        if new_tel is not None:
            ok, err = validator.validate_tel(new_tel)
            if not ok:
                return False, err
            updates.append("tel = ?")
            params.append(new_tel)
        if not updates:
            return False, "No changes were provided."
        sql = f"UPDATE user SET {', '.join(updates)}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?"
        try:
            db_manager.execute_update(sql, params + [sid])
        except DB_ERRORS:
            return False, "Update failed due to a database error."
        log_operation("UPDATE_USER", sid, f"fields={len(updates)}")
        return True, f"User {sid} updated successfully."

    def set_user_role(self, student_id, is_admin):
        sid = _clean(student_id) or ""
        target = self.get_user_credentials(sid)
        if target is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                if not is_admin and int(target["IsAdmin"] or 0) == 1:
                    admins = scalar(conn, "SELECT COUNT(*) FROM user WHERE IsAdmin = 1")
                    if admins <= 1:
                        return False, "At least one administrator must remain in the system."
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, sid),
                )
        except DB_ERRORS:
            return False, "Role update failed due to a database error."
        role = "administrator" if is_admin else "regular user"
        log_operation("SET_ROLE", sid, f"role={role}")
        return True, f"User {sid} is now a {role}."

    def delete_user(self, student_id):
        sid = _clean(student_id) or ""
        target = self.get_user_credentials(sid)
        if target is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                pending = scalar(
                    conn,
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )
                if pending:
                    return False, "This user has active loans or reservations. Return or cancel them first."
                if int(target["IsAdmin"] or 0) == 1:
                    admins = scalar(conn, "SELECT COUNT(*) FROM user WHERE IsAdmin = 1")
                    if admins <= 1:
                        return False, "The last administrator account cannot be deleted."
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DB_ERRORS:
            return False, "Deletion failed due to a database error."
        log_operation("DELETE_USER", sid, "account and history removed")
        return True, f"User {sid} has been deleted."


user_service = UserService()
