"""User account management: registration, lookup, update, permissions and deletion."""
from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD
from models.user import User
from services.errors import BusinessRuleError
from utils.database import DatabaseError, db_manager, fetch_all, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator

DB_ERROR_MSG = "A database error occurred. Please try again later."


def _operator_id():
    # Imported lazily to avoid a circular import with auth_service.
    from services.auth_service import auth_service

    user = auth_service.current_user
    return user.studentId if user else "system"


class UserService:
    """Manages user accounts. Permission checks are performed by the menus."""

    def _fail(self, operation, exc):
        log_error(operation, str(exc))
        return False, DB_ERROR_MSG

    def get_user_by_id(self, student_id):
        sid = validator.clean(student_id)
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

    def count_users(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")
        except DatabaseError:
            return 0
        return int(rows[0]["c"])

    def count_admins(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        except DatabaseError:
            return 0
        return int(rows[0]["c"])

    def register_user(self, student_id, name, password, tel=None):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_name(name)
        if not ok:
            return False, msg
        ok, msg = validator.validate_password(password)
        if not ok:
            return False, msg
        tel_value = validator.clean(tel) or None
        if tel_value is not None:
            ok, msg = validator.validate_tel(tel_value)
            if not ok:
                return False, msg

        sid = validator.clean(student_id)
        name_value = validator.clean(name)
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is not None:
                    raise BusinessRuleError(f"Student ID '{sid}' is already registered.")
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, name_value, encryptor.md5_hash(password), tel_value),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            return self._fail("REGISTER", exc)
        log_operation("REGISTER", sid, "new user registered")
        return True, f"Registration successful. Welcome, {name_value}! Your student ID is {sid}."

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update profile fields. None keeps a value; tel='' clears the contact."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(validator.clean(name))
        if tel is not None:
            if validator.clean(tel) == "":
                assignments.append("tel = NULL")
            else:
                ok, msg = validator.validate_tel(tel)
                if not ok:
                    return False, msg
                assignments.append("tel = ?")
                params.append(validator.clean(tel))
        if password:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(user.studentId)
        # Column fragments above are fixed literals; user values are bound as parameters.
        sql = "UPDATE user SET " + ", ".join(assignments) + " WHERE StudentId = ?"
        try:
            db_manager.execute_update(sql, tuple(params))
        except DatabaseError as exc:
            return self._fail("UPDATE_USER", exc)
        log_operation("UPDATE_USER", _operator_id(), f"user={user.studentId}")
        return True, "User information updated successfully."

    def set_admin_flag(self, student_id, is_admin):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if user.isAdmin == target:
            return True, "No change: the user already has that permission level."
        if target == 0 and self.count_admins() <= 1:
            return False, "Cannot remove the last administrator."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (target, user.studentId),
            )
        except DatabaseError as exc:
            return self._fail("SET_PERMISSION", exc)
        log_operation("SET_PERMISSION", _operator_id(), f"user={user.studentId} is_admin={target}")
        role = "an administrator" if target else "a regular user"
        return True, f"Permission updated: '{user.name}' is now {role}."

    def delete_user(self, student_id):
        sid = validator.clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if user.is_admin and self.count_admins() <= 1:
            return False, "Cannot delete the last administrator account."
        try:
            with db_manager.transaction() as conn:
                active = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )["c"]
                if active:
                    raise BusinessRuleError("This user still has borrowed books. Please process the returns first.")
                reservations = fetch_all(
                    conn,
                    "SELECT BookId, BookingState FROM user_book WHERE StudentId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid,),
                )
                for res in reservations:
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
                        (res["BookId"], res["BookingState"]),
                    )
                    conn.execute(
                        "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?",
                        (res["BookId"],),
                    )
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            return self._fail("DELETE_USER", exc)
        log_operation("DELETE_USER", _operator_id(), f"user={sid}")
        return True, f"User '{user.name}' ({sid}) has been deleted."

    def ensure_default_admin(self):
        """Create the default administrator if no administrator exists."""
        try:
            if self.count_admins() > 0:
                return False, "Administrator account already exists."
            existing = self.get_user_by_id(DEFAULT_ADMIN_ID)
            with db_manager.transaction() as conn:
                if existing is not None:
                    conn.execute(
                        "UPDATE user SET IsAdmin = 1, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                        (DEFAULT_ADMIN_ID,),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                        (DEFAULT_ADMIN_ID, "System Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                    )
        except DatabaseError as exc:
            return self._fail("DEFAULT_ADMIN", exc)
        log_system_event("DEFAULT_ADMIN", f"default administrator '{DEFAULT_ADMIN_ID}' created")
        return True, (
            f"Default administrator created: ID '{DEFAULT_ADMIN_ID}', password "
            f"'{DEFAULT_ADMIN_PASSWORD}'. Please change this password after logging in."
        )


user_service = UserService()
