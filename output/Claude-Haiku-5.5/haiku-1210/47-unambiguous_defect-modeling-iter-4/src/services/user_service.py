"""User account management: registration, lookup, update, role change and deletion."""
from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD
from models.entities import User
from services.book_service import remove_reservation_in_conn
from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

_DB_FAILURE = "The operation failed because of a database error. Please try again."


class UserService:
    def get_user_by_id(self, student_id):
        sid = (student_id or "").strip()
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def count_users(self) -> int:
        rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM user")
        return int(rows[0]["total"])

    def register_user(self, student_id, name, password, tel=None):
        sid = (student_id or "").strip()
        name = (name or "").strip()
        tel_value = (tel or "").strip() or None
        checks = (
            validator.validate_student_id(sid),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel_value or ""),
        )
        for ok, error in checks:
            if not ok:
                return False, error
        try:
            if self.get_user_by_id(sid) is not None:
                return False, f"Student ID '{sid}' is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, name, encryptor.md5_hash(password), tel_value),
            )
        except DatabaseError:
            return False, _DB_FAILURE
        log_operation("register", sid, "new regular user registered")
        return True, f"Registration successful! Account '{sid}' has been saved."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None means 'leave unchanged'; '' clears the contact."""
        sid = (student_id or "").strip()
        try:
            if self.get_user_by_id(sid) is None:
                return False, "User not found."
        except DatabaseError:
            return False, _DB_FAILURE
        assignments, params = [], []
        if name is not None and name.strip():
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(name.strip())
        if password:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            tel_value = tel.strip() or None
            ok, error = validator.validate_tel(tel_value or "")
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(tel_value)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                tuple(params + [sid]),
            )
        except DatabaseError:
            return False, _DB_FAILURE
        log_operation("update_user", sid, "profile updated")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin: bool):
        sid = (student_id or "").strip()
        try:
            if self.get_user_by_id(sid) is None:
                return False, "User not found."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DatabaseError:
            return False, _DB_FAILURE
        role = "administrator" if is_admin else "regular user"
        log_operation("set_role", sid, f"role set to {role}")
        return True, f"User '{sid}' is now a {role}."

    def delete_user(self, student_id):
        sid = (student_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    raise BusinessRuleError("User not found.")
                active = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                ).fetchone()["total"]
                if active:
                    raise BusinessRuleError(
                        f"This user still has {active} unreturned book(s). Ask the user to return them first."
                    )
                reserved = conn.execute(
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0", (sid,)
                ).fetchall()
                for item in reserved:
                    remove_reservation_in_conn(conn, sid, item["BookId"])
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, _DB_FAILURE
        log_operation("delete_user", sid, "user account deleted")
        return True, f"User '{sid}' has been deleted."

    def ensure_default_admin(self) -> bool:
        """Create the default administrator if the user table is empty."""
        try:
            if self.count_users() > 0:
                return False
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin) VALUES (?, ?, ?, 1)",
                (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )
        except DatabaseError as exc:
            log_error("bootstrap_admin", str(exc))
            return False
        log_operation("bootstrap", "system", "default administrator account created")
        return True


user_service = UserService()
