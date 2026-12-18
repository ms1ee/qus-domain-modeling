"""User account service: registration, lookup, update, permission and deletion."""
from services.auth_service import auth_service
from services.borrow_service import remove_reservation
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

PUBLIC_USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _actor():
    return auth_service.current_student_id() or "anonymous"


class UserService:
    """Manages user accounts. Permission checks are performed by the menus."""

    def register_user(self, student_id, name, password, tel=None):
        for ok, message in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ):
            if not ok:
                return False, message
        student_id = str(student_id)
        tel = tel or None
        try:
            with db_manager.transaction() as cur:
                cur.execute("SELECT 1 FROM user WHERE StudentId = ?", (student_id,))
                if cur.fetchone() is not None:
                    return False, f"Student ID '{student_id}' is already registered."
                cur.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (student_id, name, encryptor.md5_hash(password), tel),
                )
            log_operation("REGISTER", student_id, "new regular user registered")
            return True, f"Registration successful! Welcome, {name} (Student ID: {student_id})."
        except Exception as exc:
            log_error("REGISTER", str(exc))
            return False, "Registration failed due to a system error. Please try again."

    def get_user_by_id(self, student_id):
        """Return the full user row (including password hash) or None."""
        if not student_id:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (str(student_id),))
        return rows[0] if rows else None

    def get_all_users(self) -> list:
        """Return all users without password hashes."""
        return db_manager.execute_query(f"SELECT {PUBLIC_USER_COLUMNS} FROM user ORDER BY StudentId")

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. tel == "" clears the contact field."""
        assignments, params = [], []
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(name)
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            if tel == "":
                assignments.append("tel = NULL")
            else:
                ok, message = validator.validate_tel(tel)
                if not ok:
                    return False, message
                assignments.append("tel = ?")
                params.append(tel)
        if not assignments:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as cur:
                cur.execute("SELECT 1 FROM user WHERE StudentId = ?", (str(student_id),))
                if cur.fetchone() is None:
                    return False, "User not found."
                cur.execute(
                    f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                    (*params, str(student_id)),
                )
            log_operation("UPDATE_USER", _actor(), f"updated user {student_id}")
            return True, f"User '{student_id}' updated successfully."
        except Exception as exc:
            log_error("UPDATE_USER", str(exc))
            return False, "Update failed due to a system error."

    def set_admin(self, student_id, is_admin: bool):
        """Change a user's privilege level."""
        try:
            with db_manager.transaction() as cur:
                cur.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (str(student_id),))
                row = cur.fetchone()
                if row is None:
                    return False, "User not found."
                if not is_admin and int(row["IsAdmin"] or 0):
                    cur.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
                    if int(cur.fetchone()["c"]) <= 1:
                        return False, "Cannot demote the last administrator."
                cur.execute("UPDATE user SET IsAdmin = ? WHERE StudentId = ?",
                            (1 if is_admin else 0, str(student_id)))
            role = "an administrator" if is_admin else "a regular user"
            log_operation("CHANGE_PERMISSION", _actor(), f"user {student_id} is now {role}")
            return True, f"'{student_id}' is now {role}."
        except Exception as exc:
            log_error("CHANGE_PERMISSION", str(exc))
            return False, "Permission change failed due to a system error."

    def delete_user(self, student_id):
        """Delete a user. Users with active loans cannot be deleted; reservations are cleared."""
        student_id = str(student_id)
        try:
            with db_manager.transaction() as cur:
                cur.execute("SELECT * FROM user WHERE StudentId = ?", (student_id,))
                row = cur.fetchone()
                if row is None:
                    return False, "User not found."
                if int(row["IsAdmin"] or 0):
                    cur.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
                    if int(cur.fetchone()["c"]) <= 1:
                        return False, "Cannot delete the last administrator."
                cur.execute("SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                            (student_id,))
                if int(cur.fetchone()["c"]) > 0:
                    return False, "This user still has borrowed books. They must be returned first."
                cur.execute("SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0",
                            (student_id,))
                reservations = [item["BookId"] for item in cur.fetchall()]
                for book_id in reservations:
                    remove_reservation(cur, student_id, book_id)
                cur.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                cur.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
            log_operation("DELETE_USER", _actor(), f"deleted user {student_id}")
            return True, f"User '{student_id}' deleted successfully."
        except Exception as exc:
            log_error("DELETE_USER", str(exc))
            return False, "Deletion failed due to a system error."


user_service = UserService()
