"""User account management service."""
from models.entities import User
from utils.database import GENERIC_DB_MESSAGE, DatabaseError, TransactionAbort, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _operator():
    # Imported lazily to avoid a circular import with auth_service.
    from services.auth_service import auth_service
    user = auth_service.current_user
    return user.student_id if user else "system"


class UserService:
    def get_user_by_id(self, student_id):
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        student_id = (student_id or "").strip()
        name = (name or "").strip()
        tel_clean = (str(tel).strip() if tel is not None else "") or None

        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_name(name)
        if not ok:
            return False, msg
        ok, msg = validator.validate_password(password)
        if not ok:
            return False, msg
        ok, msg = validator.validate_tel(tel_clean or "")
        if not ok:
            return False, msg

        password_hash = encryptor.md5_hash(password)
        try:
            with db_manager.transaction() as tx:
                if tx.query("SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)):
                    raise TransactionAbort(f"Student ID '{student_id}' is already registered.")
                tx.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (student_id, name, password_hash, tel_clean),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, GENERIC_DB_MESSAGE

        log_operation("REGISTER", student_id, f"User registered (name={name})")
        return True, f"Registration successful! Welcome, {name}. Your student ID is {student_id}."

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update name, contact or password. None means 'unchanged'. Returns (bool, str)."""
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        sets, params = [], []
        if name is not None:
            ok, msg = validator.validate_name(name.strip())
            if not ok:
                return False, msg
            sets.append("Name = ?")
            params.append(name.strip())
        if tel is not None:
            clean = tel.strip()
            ok, msg = validator.validate_tel(clean)
            if not ok:
                return False, msg
            sets.append("tel = ?")
            params.append(clean or None)
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            sets.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not sets:
            return False, "No changes were specified."
        sets.append("UpdateTime = CURRENT_TIMESTAMP")
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(sets)} WHERE StudentId = ?",
                tuple(params) + (student_id,),
            )
        except DatabaseError:
            return False, GENERIC_DB_MESSAGE
        log_operation("UPDATE_USER", _operator(), f"Updated user {student_id}")
        return True, f"User {student_id} updated successfully."

    def set_admin_flag(self, student_id, is_admin):
        """Change a user's privilege level. Returns (bool, str)."""
        try:
            with db_manager.transaction() as tx:
                rows = tx.query("SELECT IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if not rows:
                    raise TransactionAbort("User not found.")
                if not is_admin and rows[0]["IsAdmin"] == 1:
                    count = tx.query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]
                    if int(count or 0) <= 1:
                        raise TransactionAbort("Cannot remove the last administrator.")
                tx.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, student_id),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, GENERIC_DB_MESSAGE
        role = "Administrator" if is_admin else "Regular user"
        log_operation("PERMISSION_CHANGE", _operator(), f"User {student_id} set to {role}")
        return True, f"Permission of {student_id} changed to {role}."

    def delete_user(self, student_id):
        """Delete a user. Blocked while the user has active loans or reservations."""
        try:
            with db_manager.transaction() as tx:
                if not tx.query("SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)):
                    raise TransactionAbort("User not found.")
                active = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (student_id,),
                )[0]["c"]
                if int(active or 0) > 0:
                    raise TransactionAbort("This user still has active loans or reservations and cannot be deleted.")
                tx.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                tx.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, GENERIC_DB_MESSAGE
        log_operation("DELETE_USER", _operator(), f"Deleted user {student_id}")
        return True, f"User {student_id} deleted."


user_service = UserService()
