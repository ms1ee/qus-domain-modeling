"""User management service: registration, lookup, update, delete and privilege control."""
from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD
from models.entities import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    def _fetch(self, student_id):
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        return User.from_row(rows[0]) if rows else None

    def get_user_by_id(self, student_id):
        try:
            return self._fetch(_clean(student_id))
        except DatabaseError:
            return None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def count_users(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")
            return int(rows[0]["cnt"]) if rows else 0
        except DatabaseError:
            return 0

    def create_user(self, student_id, name, password, tel=None, is_admin=False, operator="system"):
        """Create a user with an MD5-hashed password. Returns (success, message)."""
        sid = _clean(student_id)
        uname = _clean(name)
        contact = _clean(tel) or None
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_name(uname)
        if not ok:
            return False, err
        ok, err = validator.validate_password(password)
        if not ok:
            return False, err
        ok, err = validator.validate_contact(contact)
        if not ok:
            return False, err
        try:
            if self._fetch(sid) is not None:
                return False, f"Student ID {sid} is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, uname, encryptor.md5_hash(password), 1 if is_admin else 0, contact),
            )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        role = "administrator" if is_admin else "regular user"
        log_operation("create_user", operator, f"student_id={sid}, role={role}")
        return True, f"User {sid} ({uname}) registered successfully as a {role}."

    def register_user(self, student_id, name, password, tel=None):
        """Self-registration of a regular user. Returns (success, message)."""
        ok, msg = self.create_user(student_id, name, password, tel, is_admin=False, operator=_clean(student_id))
        if ok:
            return True, f"Registration successful! Welcome, {_clean(name)}. Your student ID is {_clean(student_id)}."
        return False, msg

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update name, contact and/or password. None means 'do not change'."""
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            assignments.append("Name = ?")
            params.append(_clean(name))
        if tel is not None:
            ok, err = validator.validate_contact(tel)
            if not ok:
                return False, err
            assignments.append("tel = ?")
            params.append(_clean(tel) or None)
        if password is not None:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", params + [sid]
            )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("update_user", sid, ", ".join(a.split(" =")[0] for a in assignments[:-1]))
        return True, f"User {sid} updated successfully."

    def set_user_privilege(self, student_id, is_admin, operator="system"):
        """Grant or revoke administrator rights. Returns (success, message)."""
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        flag = 1 if is_admin else 0
        if user.is_admin == flag:
            return True, f"User {sid} already has this role."
        try:
            if flag == 0:
                rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
                if rows and int(rows[0]["cnt"]) <= 1:
                    return False, "Cannot demote the last administrator."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (flag, sid),
            )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("set_privilege", operator, f"student_id={sid}, admin={flag}")
        role = "an administrator" if flag else "a regular user"
        return True, f"User {sid} is now {role}."

    def delete_user(self, student_id, operator="system"):
        """Delete a user. Refused while books are on loan. Returns (success, message)."""
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.tx_query(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )
                active = int(rows[0]["cnt"]) if rows else 0
                if active:
                    return False, (f"User {sid} still has {active} unreturned book(s). "
                                   "Returns must be completed before deletion.")
                reservations = db_manager.tx_query(
                    conn,
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0",
                    (sid,),
                )
                for item in reservations:
                    db_manager.tx_update(
                        conn,
                        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 "
                        "THEN NumBookinged - 1 ELSE 0 END WHERE BookId = ?",
                        (item["BookId"],),
                    )
                db_manager.tx_update(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                db_manager.tx_update(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("delete_user", operator, f"student_id={sid}")
        return True, f"User {sid} has been deleted."

    def ensure_default_admin(self):
        """Create the bootstrap administrator when no administrator exists."""
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
            if rows and int(rows[0]["cnt"]) > 0:
                return False
        except DatabaseError:
            return False
        ok, _ = self.create_user(DEFAULT_ADMIN_ID, "Administrator", DEFAULT_ADMIN_PASSWORD,
                                 None, is_admin=True, operator="system")
        return ok


user_service = UserService()
