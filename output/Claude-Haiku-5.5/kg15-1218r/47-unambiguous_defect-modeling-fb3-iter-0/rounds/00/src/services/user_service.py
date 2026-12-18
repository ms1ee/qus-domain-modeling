"""User account management service."""

from models.user import User
from services.auth_service import auth_service
from services.borrow_service import count_user_loans, remove_queue_entry
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


def _actor():
    return auth_service.current_student_id() or "system"


def _count_admins(conn):
    rows = db_manager.tx_query(conn, "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
    return int(rows[0]["c"]) if rows else 0


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        sid = _clean(student_id)
        display_name = _clean(name)
        tel_value = _clean(tel) or None

        checks = [
            validator.validate_student_id(sid),
            validator.validate_name(display_name),
            validator.validate_password(password),
        ]
        if tel_value is not None:
            checks.append(validator.validate_tel(tel_value))
        for ok, error in checks:
            if not ok:
                return False, error

        try:
            with db_manager.transaction() as conn:
                if db_manager.tx_query(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, f"Student ID {sid} is already registered."
                db_manager.tx_update(
                    conn,
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, display_name, encryptor.md5_hash(password), tel_value),
                )
        except DatabaseError as exc:
            return False, str(exc)

        log_operation("REGISTER", _actor(), f"new regular user {sid}")
        return True, f"Registration successful! Welcome, {display_name}. You can log in with student ID {sid}."

    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."

        assignments = []
        params = []
        if name is not None:
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(_clean(name))
        if password is not None and password != "":
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            tel_value = _clean(tel) or None
            if tel_value is not None:
                ok, error = validator.validate_tel(tel_value)
                if not ok:
                    return False, error
            assignments.append("tel = ?")
            params.append(tel_value)

        if not assignments:
            return False, "No changes were specified."

        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                tuple(params),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("UPDATE_USER", _actor(), f"updated {sid}")
        return True, f"User {sid} was updated successfully."

    def set_user_role(self, student_id, is_admin):
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        make_admin = bool(is_admin)
        current = auth_service.current_student_id()
        if current == sid and not make_admin:
            return False, "You cannot remove your own administrator privilege."
        if user.is_administrator == make_admin:
            return True, f"User {sid} already has the role {user.role_name}."
        try:
            with db_manager.transaction() as conn:
                if not make_admin and _count_admins(conn) <= 1:
                    return False, "At least one administrator must remain in the system."
                db_manager.tx_update(
                    conn,
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if make_admin else 0, sid),
                )
        except DatabaseError as exc:
            return False, str(exc)
        new_role = "Administrator" if make_admin else "Regular User"
        log_operation("ROLE_CHANGE", _actor(), f"{sid} -> {new_role}")
        return True, f"User {sid} is now a {new_role}."

    def delete_user(self, student_id):
        sid = _clean(student_id)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        if auth_service.current_student_id() == sid:
            return False, "You cannot delete the account you are currently logged into."
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.tx_query(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    return False, f"User {sid} was not found."
                target = User.from_row(rows[0])
                if target.is_administrator and _count_admins(conn) <= 1:
                    return False, "The last administrator cannot be deleted."
                loans = count_user_loans(conn, sid)
                if loans:
                    return False, (
                        f"User {sid} still has {loans} borrowed book(s). "
                        "The books must be returned before deletion."
                    )
                while True:
                    pending = db_manager.tx_query(
                        conn,
                        "SELECT BookId, BookingState FROM user_book "
                        "WHERE StudentId = ? AND BookingState > 0 LIMIT 1",
                        (sid,),
                    )
                    if not pending:
                        break
                    remove_queue_entry(conn, pending[0]["BookId"], sid, int(pending[0]["BookingState"]))
                db_manager.tx_update(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                db_manager.tx_update(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            log_error("delete_user", str(exc))
            return False, str(exc)
        log_operation("DELETE_USER", _actor(), f"deleted {sid}")
        return True, f"User {sid} has been deleted."


user_service = UserService()
