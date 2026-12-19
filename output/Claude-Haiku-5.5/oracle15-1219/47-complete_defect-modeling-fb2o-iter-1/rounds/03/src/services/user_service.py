"""User management: registration, lookup, update, deletion and role changes."""
from models.entities import User
from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean, validator


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        sid = clean(student_id)
        uname = clean(name)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message
        ok, message = validator.validate_name(uname)
        if not ok:
            return False, message
        ok, message = validator.validate_password(password)
        if not ok:
            return False, message
        phone = clean(tel) or None
        if phone is not None:
            ok, message = validator.validate_tel(phone)
            if not ok:
                return False, message
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, uname, encryptor.md5_hash(password), phone),
            )
        except DatabaseError:
            return False, "Registration failed because of a database error. Please try again."
        log_operation("REGISTER_USER", sid, f"name={uname}")
        return True, f"Registration successful! Welcome, {uname} (Student ID: {sid})."

    def get_user_by_id(self, student_id):
        """Return the User with the given student ID, or None."""
        sid = clean(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        """Return all users ordered by student ID."""
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def count_admins(self) -> int:
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")
        except DatabaseError:
            return 0
        return rows[0]["total"] if rows else 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact of a user. Returns (success, message)."""
        sid = clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, f"User '{sid}' not found."
        assignments, params = [], []
        new_name = clean(name)
        if new_name:
            ok, message = validator.validate_name(new_name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(new_name)
        if password is not None and clean(password) != "":
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        new_tel = clean(tel)
        if new_tel:
            ok, message = validator.validate_tel(new_tel)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(new_tel)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", params
            )
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("UPDATE_USER", sid, f"fields={len(assignments) - 1}")
        return True, f"User '{sid}' updated successfully."

    def delete_user(self, student_id):
        """Delete a user and their circulation records. Returns (success, message)."""
        sid = clean(student_id)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    raise BusinessRuleError(f"User '{sid}' not found.")
                if row["IsAdmin"]:
                    admins = conn.execute("SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1").fetchone()["total"]
                    if admins <= 1:
                        raise BusinessRuleError("Cannot delete the last administrator account.")
                active = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()["total"]
                if active:
                    raise BusinessRuleError(
                        f"User still has {active} borrowed book(s). The books must be returned first."
                    )
                reservations = conn.execute(
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0", (sid,)
                ).fetchall()
                for reservation in reservations:
                    conn.execute(
                        "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?",
                        (reservation["BookId"],),
                    )
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("DELETE_USER", sid, "user and circulation records removed")
        return True, f"User '{sid}' deleted successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges. Returns (success, message)."""
        sid = clean(student_id)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    raise BusinessRuleError(f"User '{sid}' not found.")
                if bool(row["IsAdmin"]) == bool(is_admin):
                    raise BusinessRuleError(f"User '{sid}' already has this role.")
                if row["IsAdmin"] and not is_admin:
                    admins = conn.execute("SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1").fetchone()["total"]
                    if admins <= 1:
                        raise BusinessRuleError("Cannot remove administrator rights from the last administrator.")
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, sid),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Role update failed because of a database error."
        role = "administrator" if is_admin else "regular user"
        log_operation("SET_ROLE", sid, f"role={role}")
        return True, f"User '{sid}' is now a {role}."


user_service = UserService()
