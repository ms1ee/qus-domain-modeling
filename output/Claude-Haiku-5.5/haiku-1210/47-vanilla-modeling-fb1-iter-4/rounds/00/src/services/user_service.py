"""User account management service."""
from models.user import User
from utils.database import DB_ERRORS, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

USER_COLUMNS = "StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime"


class UserService:
    """CRUD operations and authentication for user accounts."""

    def get_user_by_id(self, student_id):
        """Return the User with this student ID, or None."""
        if student_id is None:
            return None
        try:
            rows = db_manager.execute_query(
                f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?",
                (str(student_id).strip(),),
            )
        except DB_ERRORS:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        """Return all users ordered by student ID."""
        try:
            rows = db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")
        except DB_ERRORS:
            return []
        return [User.from_row(row) for row in rows]

    def authenticate(self, student_id, password):
        """Return the User if the credentials match (MD5 comparison), else None."""
        if password is None:
            return None
        user = self.get_user_by_id(student_id)
        if user is None:
            return None
        if user.password == encryptor.md5_hash(password):
            return user
        return None

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        student_id = "" if student_id is None else str(student_id).strip()
        name = "" if name is None else str(name).strip()
        tel = None if tel is None or str(tel).strip() == "" else str(tel).strip()

        checks = [
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_contact(tel),
        ]
        for ok, error in checks:
            if not ok:
                return False, error

        try:
            with db_manager.transaction() as conn:
                existing = conn.execute(
                    "SELECT 1 FROM user WHERE StudentId = ?", (student_id,)
                ).fetchone()
                if existing is not None:
                    registered = True
                else:
                    registered = False
                    conn.execute(
                        "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime) "
                        "VALUES (?, ?, ?, 0, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                        (student_id, name, encryptor.md5_hash(password), tel),
                    )
        except DB_ERRORS as exc:
            log_error("REGISTER", str(exc))
            return False, "Registration failed because of a database error. Please try again."

        if registered:
            return False, f"Student ID '{student_id}' is already registered."
        log_operation("REGISTER", student_id, "new regular user registered")
        return True, f"Registration successful! Student ID {student_id} has been saved. You can now log in."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact of a user. Returns (success, message)."""
        if name is None and password is None and tel is None:
            return False, "No changes were provided."
        if self.get_user_by_id(student_id) is None:
            return False, f"User '{student_id}' does not exist."

        assignments, params = [], []
        if name is not None:
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if password is not None:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, error = validator.validate_contact(tel)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(str(tel).strip() or None)

        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(student_id)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", params
            )
        except DB_ERRORS:
            return False, "Update failed because of a database error."
        log_operation("USER_UPDATE", student_id, "user information modified")
        return True, f"User '{student_id}' has been updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges. Returns (success, message)."""
        if self.get_user_by_id(student_id) is None:
            return False, f"User '{student_id}' does not exist."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, student_id),
            )
        except DB_ERRORS:
            return False, "Role change failed because of a database error."
        role = "administrator" if is_admin else "regular user"
        log_operation("ROLE_CHANGE", student_id, f"role set to {role}")
        return True, f"User '{student_id}' is now a {role}."

    def delete_user(self, student_id):
        """Delete a user. Users with unreturned books cannot be deleted."""
        try:
            with db_manager.transaction() as conn:
                result = self._delete_in_tx(conn, student_id)
        except DB_ERRORS as exc:
            log_error("USER_DELETE", str(exc))
            return False, "Deletion failed because of a database error."
        if result[0]:
            log_operation("USER_DELETE", student_id, "user account deleted")
        return result

    def _delete_in_tx(self, conn, student_id):
        exists = conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (student_id,)).fetchone()
        if exists is None:
            return False, f"User '{student_id}' does not exist."
        active = conn.execute(
            "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BorrowState = 1",
            (student_id,),
        ).fetchone()["n"]
        if active:
            return False, f"User '{student_id}' still has {active} unreturned book(s) and cannot be deleted."

        # Release reservation queue positions held by this user.
        reservations = conn.execute(
            "SELECT BookId, BookingState FROM user_book WHERE StudentId = ? AND BookingState > 0",
            (student_id,),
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
        conn.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
        conn.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
        return True, f"User '{student_id}' has been deleted."


user_service = UserService()
