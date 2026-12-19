"""User account management: registration, lookup, update, role changes and deletion."""
from models.entities import User
from services.auth_service import auth_service
from services.borrow_service import remove_reservation
from utils.database import DatabaseError, db_manager, fetch_all
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import is_blank, validator


def _actor(target_student_id: str) -> str:
    """User recorded in the operation log: the logged-in operator, else the affected account."""
    current = auth_service.current_user
    if current is not None:
        return current.student_id
    return target_student_id or "system"


class UserService:
    """User account business logic."""

    def register_user(self, student_id, name, password, tel=None):
        """Register a new account. Returns (bool success, str message).

        The very first account in an empty system becomes an administrator.
        """
        sid = "" if student_id is None else str(student_id).strip()
        uname = "" if name is None else str(name).strip()
        checks = [
            validator.validate_student_id(sid),
            validator.validate_name(uname),
            validator.validate_password(password),
        ]
        tel_value = None
        if not is_blank(tel):
            tel_value = str(tel).strip()
            checks.append(validator.validate_tel(tel_value))
        for ok, err in checks:
            if not ok:
                return False, err

        is_admin = 0
        try:
            with db_manager.transaction() as conn:
                if fetch_all(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, f"Student ID '{sid}' is already registered."
                total = fetch_all(conn, "SELECT COUNT(*) AS cnt FROM user")[0]["cnt"]
                is_admin = 1 if int(total) == 0 else 0
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime) "
                    "VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                    (sid, uname, encryptor.md5_hash(password), is_admin, tel_value),
                )
        except DatabaseError:
            return False, "Registration failed because of a database error. Please try again."

        log_operation("register_user", _actor(sid),
                      f"registered student={sid} admin={is_admin}")
        if is_admin:
            return True, ("Registration successful. As the first account in the system, "
                          "this user has been granted administrator privileges.")
        return True, f"Registration successful! Student ID {sid} can now log in."

    def get_user_by_id(self, student_id):
        """Return the User with this student ID, or None."""
        sid = "" if student_id is None else str(student_id).strip()
        if not sid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self) -> list:
        """All users ordered by student ID."""
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(r) for r in rows]

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update user fields. None keeps a field; tel '' clears it. Returns (bool, message)."""
        sid = "" if student_id is None else str(student_id).strip()
        assignments = []
        params = []
        if name is not None:
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if tel is not None:
            if str(tel) == "":
                assignments.append("tel = NULL")
            else:
                ok, err = validator.validate_tel(tel)
                if not ok:
                    return False, err
                assignments.append("tel = ?")
                params.append(str(tel).strip())
        if password is not None:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were entered."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")

        try:
            with db_manager.transaction() as conn:
                if not fetch_all(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, "User not found."
                conn.execute(
                    f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                    tuple(params) + (sid,),
                )
        except DatabaseError:
            return False, "Update failed because of a database error."

        log_operation("update_user", _actor(sid), f"updated user={sid}")
        return True, "User information updated successfully."

    def delete_user(self, student_id):
        """Delete a user. Active loans block deletion; reservations are cancelled.

        Returns (bool success, str message).
        """
        sid = "" if student_id is None else str(student_id).strip()
        me = auth_service.current_user
        if me is not None and me.student_id == sid:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                if not fetch_all(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, "User not found."
                active = fetch_all(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )[0]["cnt"]
                if int(active) > 0:
                    return False, (f"This user still has {active} book(s) on loan. "
                                   "The books must be returned before deletion.")
                reservations = fetch_all(
                    conn,
                    "SELECT DISTINCT BookId FROM user_book WHERE StudentId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid,),
                )
                for row in reservations:
                    remove_reservation(conn, sid, row["BookId"])
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."

        log_operation("delete_user", _actor(sid), f"deleted user={sid}")
        return True, f"User {sid} and their circulation history have been deleted."

    def set_admin_role(self, student_id, is_admin: bool):
        """Grant or revoke administrator privileges. Returns (bool success, str message)."""
        sid = "" if student_id is None else str(student_id).strip()
        me = auth_service.current_user
        if me is not None and me.student_id == sid and not is_admin:
            return False, "You cannot remove your own administrator privileges."
        new_value = 1 if is_admin else 0
        try:
            with db_manager.transaction() as conn:
                rows = fetch_all(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    return False, "User not found."
                if new_value == 0 and int(rows[0]["IsAdmin"] or 0) == 1:
                    admins = fetch_all(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")[0]["cnt"]
                    if int(admins) <= 1:
                        return False, "At least one administrator must remain in the system."
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (new_value, sid),
                )
        except DatabaseError as exc:
            log_error("set_admin_role", str(exc))
            return False, "Role change failed because of a database error."

        role = "administrator" if new_value else "regular user"
        log_operation("change_role", _actor(sid), f"user={sid} role={role}")
        return True, f"User {sid} is now a {role}."


user_service = UserService()
