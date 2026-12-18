"""User account management: registration, lookup, update, role changes and deletion."""
from models.user import User
from services.common import remove_reservation
from utils.database import DatabaseError, OperationError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


def _operator() -> str:
    from services.auth_service import auth_service  # lazy import avoids a circular dependency
    user = auth_service.current_user
    return user.student_id if user else "system"


class UserService:
    """CRUD operations on user accounts."""

    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self) -> list:
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def count_users(self) -> int:
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")
        return int(rows[0]["c"]) if rows else 0

    def verify_password(self, user, password) -> bool:
        if user is None or password is None:
            return False
        return user.password == encryptor.md5_hash(password)

    @staticmethod
    def _count_admins(tx) -> int:
        return int(tx.query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"])

    def register_user(self, student_id, name, password, tel=None) -> tuple:
        sid = _clean(student_id)
        name_c = _clean(name)
        tel_c = _clean(tel)
        for ok, error in (
            validator.validate_student_id(sid),
            validator.validate_name(name_c),
            validator.validate_password(password),
            validator.validate_contact(tel_c),
        ):
            if not ok:
                return False, error
        try:
            with db_manager.transaction() as tx:
                if tx.query("SELECT 1 FROM user WHERE StudentId = ?", (sid,)):
                    raise OperationError(f"Student ID {sid} is already registered.")
                tx.update(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, name_c, encryptor.md5_hash(password), tel_c or None),
                )
        except OperationError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Registration failed because of a database error."
        log_operation("register_user", sid, f"Registered user '{name_c}'")
        return True, f"Registration successful! Welcome, {name_c}. Your student ID is {sid}."

    def update_user(self, student_id, name=None, password=None, tel=None) -> tuple:
        """Update fields that are not None. An empty password keeps the current one; tel '' clears it."""
        sid = _clean(student_id)
        fields = {}
        if name is not None:
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            fields["Name"] = _clean(name)
        if password:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            fields["Password"] = encryptor.md5_hash(password)
        if tel is not None:
            ok, error = validator.validate_contact(tel)
            if not ok:
                return False, error
            fields["tel"] = _clean(tel) or None
        if not fields:
            return False, "No changes were specified."
        set_clause = ", ".join(f"{column} = ?" for column in fields)
        params = list(fields.values()) + [sid]
        try:
            with db_manager.transaction() as tx:
                if not tx.query("SELECT 1 FROM user WHERE StudentId = ?", (sid,)):
                    raise OperationError("User not found.")
                tx.update(
                    f"UPDATE user SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    params,
                )
        except OperationError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("update_user", _operator(), f"Updated user {sid}: {', '.join(fields)}")
        return True, "User information updated successfully."

    def delete_user(self, student_id) -> tuple:
        """Delete a user. Refused while the user has unreturned books or is the last administrator."""
        sid = _clean(student_id)
        if sid and sid == _operator():
            return False, "You cannot delete the account you are currently logged in with."
        try:
            with db_manager.transaction() as tx:
                rows = tx.query("SELECT * FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    raise OperationError("User not found.")
                active = int(tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )[0]["c"])
                if active:
                    raise OperationError(
                        f"User still has {active} unreturned book(s). Return them before deleting the account."
                    )
                if int(rows[0]["IsAdmin"] or 0) == 1 and self._count_admins(tx) <= 1:
                    raise OperationError("Cannot delete the last administrator.")
                reservations = tx.query(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookingState > 0 ORDER BY BookingState DESC",
                    (sid,),
                )
                for record in reservations:
                    remove_reservation(tx, record)
                tx.update("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                tx.update("DELETE FROM user WHERE StudentId = ?", (sid,))
        except OperationError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("delete_user", _operator(), f"Deleted user {sid}")
        return True, f"User {sid} and their circulation records were deleted."

    def set_role(self, student_id, is_admin: bool) -> tuple:
        """Grant or revoke administrator privileges."""
        sid = _clean(student_id)
        if sid and sid == _operator():
            return False, "You cannot change your own role."
        try:
            with db_manager.transaction() as tx:
                rows = tx.query("SELECT * FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    raise OperationError("User not found.")
                currently_admin = int(rows[0]["IsAdmin"] or 0) == 1
                if currently_admin and not is_admin and self._count_admins(tx) <= 1:
                    raise OperationError("At least one administrator must remain.")
                tx.update(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, sid),
                )
        except OperationError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Role change failed because of a database error."
        role = "an administrator" if is_admin else "a regular user"
        log_operation("set_role", _operator(), f"User {sid} set to {role}")
        return True, f"User {sid} is now {role}."


user_service = UserService()
