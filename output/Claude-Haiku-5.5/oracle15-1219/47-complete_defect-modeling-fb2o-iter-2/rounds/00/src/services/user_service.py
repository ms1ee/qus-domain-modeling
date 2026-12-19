"""User account services: registration, lookup, profile updates, roles and deletion."""

from models.entities import User
from services.auth_service import auth_service
from utils.database import DB_ERRORS, BusinessRuleError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator


class UserService:
    """Business operations on user accounts. Permission checks happen in the menus."""

    def register_user(self, student_id, name, password, tel=None):
        sid = clean_text(student_id)
        user_name = clean_text(name)
        contact = clean_text(tel) or None
        for ok, message in (
            validator.validate_student_id(sid),
            validator.validate_name(user_name),
            validator.validate_password(password),
            validator.validate_tel(contact or ""),
        ):
            if not ok:
                return False, message
        try:
            if self.get_user_by_id(sid) is not None:
                return False, f"Student ID '{sid}' is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, user_name, encryptor.md5_hash(password), contact),
            )
        except DB_ERRORS as exc:
            log_error("register_user", str(exc))
            return False, "Registration failed because of a database error."
        log_operation("register_user", sid, "new regular user registered")
        return True, f"Registration successful! Welcome, {user_name} (Student ID: {sid})."

    def get_user_by_id(self, student_id):
        sid = clean_text(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def count_users(self) -> int:
        return int(db_manager.execute_query("SELECT COUNT(*) AS total FROM user")[0]["total"])

    def count_administrators(self) -> int:
        return int(db_manager.execute_query("SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")[0]["total"])

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None or empty values keep the current value."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        new_name = user.name
        if clean_text(name):
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            new_name = clean_text(name)
        new_password = user.password
        if password:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            new_password = encryptor.md5_hash(password)
        new_tel = user.tel
        if tel is not None and clean_text(tel) != "":
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
            new_tel = clean_text(tel)
        try:
            db_manager.execute_update(
                "UPDATE user SET Name = ?, Password = ?, tel = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (new_name, new_password, new_tel, user.student_id),
            )
        except DB_ERRORS as exc:
            log_error("update_user", str(exc))
            return False, "Update failed because of a database error."
        log_operation("update_user", auth_service.operator_id(), f"user={user.student_id}")
        return True, f"User '{user.student_id}' updated successfully."

    def set_user_role(self, student_id, is_admin: bool):
        """Grant or revoke administrator privileges."""
        sid = clean_text(student_id)
        try:
            user = self.get_user_by_id(sid)
            if user is None:
                return False, "User not found."
            if not is_admin and user.is_administrator and self.count_administrators() <= 1:
                return False, "Cannot demote the last administrator account."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DB_ERRORS as exc:
            log_error("set_user_role", str(exc))
            return False, "Permission change failed because of a database error."
        role = "an administrator" if is_admin else "a regular user"
        log_operation("set_role", auth_service.operator_id(), f"user={sid} role={role}")
        return True, f"'{user.name}' ({sid}) is now {role}."

    def delete_user(self, student_id):
        """Delete a user. Refused while the user still has books on loan."""
        sid = clean_text(student_id)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT Name, IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    raise BusinessRuleError("User not found.")
                if int(row["IsAdmin"] or 0) == 1:
                    admins = conn.execute("SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1").fetchone()["total"]
                    if admins <= 1:
                        raise BusinessRuleError("Cannot delete the last administrator account.")
                active = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()["total"]
                if active:
                    raise BusinessRuleError(
                        f"This user still has {active} book(s) on loan. Ask the user to return them first."
                    )
                reservations = conn.execute(
                    "SELECT BookId, BookingState FROM user_book WHERE StudentId = ? AND BookingState > 0", (sid,)
                ).fetchall()
                for reservation in reservations:
                    conn.execute(
                        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
                        "WHERE BookId = ?",
                        (reservation["BookId"],),
                    )
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
                        (reservation["BookId"], reservation["BookingState"]),
                    )
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("delete_user", str(exc))
            return False, "Deletion failed because of a database error."
        log_operation("delete_user", auth_service.operator_id(), f"user={sid}")
        return True, f"User '{sid}' has been deleted."


user_service = UserService()
