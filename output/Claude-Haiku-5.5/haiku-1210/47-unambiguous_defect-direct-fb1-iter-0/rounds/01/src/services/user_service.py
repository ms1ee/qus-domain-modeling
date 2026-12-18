"""User account management (CRUD, privileges)."""

from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _public(row):
    """Return a user dict without the password hash."""
    if row is None:
        return None
    user = dict(row)
    user.pop("Password", None)
    return user


class UserService:
    def get_user_by_id(self, student_id):
        sid = str(student_id or "").strip()
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return _public(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [_public(row) for row in rows]

    def _admin_count(self, conn):
        rows = db_manager.tx_query(conn, "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return int(rows[0]["c"])

    def register_user(self, student_id, name, password, tel=None):
        sid = str(student_id or "").strip()
        name_text = str(name or "").strip()
        contact = "" if tel is None else str(tel).strip()
        checks = (
            validator.validate_student_id(sid),
            validator.validate_name(name_text),
            validator.validate_password(password),
            validator.validate_contact(contact),
        )
        for ok, msg in checks:
            if not ok:
                return False, msg
        exists = []
        try:
            with db_manager.transaction() as conn:
                exists = db_manager.tx_query(
                    conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)
                )
                if not exists:
                    db_manager.tx_update(
                        conn,
                        "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) "
                        "VALUES (?, ?, ?, 0, ?)",
                        (sid, name_text, encryptor.md5_hash(password), contact or None),
                    )
        except DatabaseError:
            return False, "Registration failed because of a database error."
        if exists:
            return False, f"Student ID {sid} is already registered."
        log_operation("REGISTER", sid, "new account created")
        return True, f"Registration successful! Welcome, {name_text}. Your student ID is {sid}."

    def update_user(self, student_id, name=None, tel=None, password=None):
        sid = str(student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments = []
        params = []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if tel is not None:
            ok, msg = validator.validate_contact(tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(str(tel).strip() or None)
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were specified."
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                params + [sid],
            )
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("UPDATE_USER", sid, f"fields updated: {len(assignments)}")
        return True, "User information updated successfully."

    def set_admin_privilege(self, student_id, is_admin, operator_id):
        sid = str(student_id or "").strip()
        if sid == str(operator_id or ""):
            return False, "You cannot change your own administrator privilege."
        result = None
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.tx_query(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    result = (False, "User not found.")
                elif not is_admin and int(rows[0]["IsAdmin"]) == 1 and self._admin_count(conn) <= 1:
                    result = (False, "At least one administrator must remain in the system.")
                else:
                    db_manager.tx_update(conn, "UPDATE user SET IsAdmin = ? WHERE StudentId = ?",
                                         (1 if is_admin else 0, sid))
                    result = (True, f"User {sid} is now "
                                    f"{'an administrator' if is_admin else 'a regular user'}.")
        except DatabaseError:
            return False, "Privilege change failed because of a database error."
        if result[0]:
            log_operation("SET_PRIVILEGE", operator_id, f"target={sid} admin={bool(is_admin)}")
        return result

    def delete_user(self, student_id, operator_id):
        sid = str(student_id or "").strip()
        if sid == str(operator_id or ""):
            return False, "You cannot delete the account you are logged in with."
        result = None
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.tx_query(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                active = db_manager.tx_query(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )
                if not rows:
                    result = (False, "User not found.")
                elif int(active[0]["c"]) > 0:
                    result = (False, "User has active loans or reservations. Return books and "
                                     "cancel reservations first.")
                elif int(rows[0]["IsAdmin"]) == 1 and self._admin_count(conn) <= 1:
                    result = (False, "Cannot delete the last administrator account.")
                else:
                    db_manager.tx_update(conn, "DELETE FROM borrow_history WHERE StudentId = ?", (sid,))
                    db_manager.tx_update(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                    db_manager.tx_update(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
                    result = (True, f"User {sid} deleted.")
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        if result[0]:
            log_operation("DELETE_USER", operator_id, f"deleted user {sid}")
        return result


user_service = UserService()
