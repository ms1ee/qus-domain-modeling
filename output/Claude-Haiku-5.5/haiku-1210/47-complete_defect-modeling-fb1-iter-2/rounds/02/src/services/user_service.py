"""User account management service."""
from models.user import User
from utils.database import BusinessRuleError, DatabaseError, db_manager  # noqa: F401
from utils.database import FRIENDLY_DB_ERROR
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"


def _norm(value):
    return "" if value is None else str(value).strip()


class UserService:
    """Business logic for user accounts."""

    def get_user_by_id(self, student_id):
        sid = _norm(student_id)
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
        return [User.from_row(r) for r in rows]

    def count_users(self):
        return db_manager.scalar("SELECT COUNT(*) AS c FROM user")

    def count_admins(self):
        return db_manager.scalar("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")

    def get_active_loan_count(self, student_id):
        return db_manager.scalar(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
            (_norm(student_id),),
        )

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
        ok, msg = validator.validate_tel(tel)
        if not ok:
            return False, msg
        sid = _norm(student_id)
        clean_name = _norm(name)
        tel_value = _norm(tel) or None
        try:
            if self.get_user_by_id(sid) is not None:
                return False, "This student ID is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, clean_name, encryptor.md5_hash(password), tel_value),
            )
        except DatabaseError:
            return False, FRIENDLY_DB_ERROR
        log_operation("REGISTER", sid, "user account created")
        return True, f"Registration successful! Welcome, {clean_name}. Your student ID is {sid}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = _norm(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        sets, params = [], []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            sets.append("Name = ?")
            params.append(_norm(name))
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            sets.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            sets.append("tel = ?")
            params.append(_norm(tel) or None)
        if not sets:
            return False, "No changes were provided."
        sets.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(f"UPDATE user SET {', '.join(sets)} WHERE StudentId = ?", tuple(params))
        except DatabaseError:
            return False, FRIENDLY_DB_ERROR
        log_operation("UPDATE_USER", sid, "user information updated")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if user.isAdmin == target:
            return False, f"User is already {'an administrator' if target else 'a regular user'}."
        try:
            if target == 0 and self.count_admins() <= 1:
                return False, "Cannot revoke the last administrator."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (target, user.studentId),
            )
        except DatabaseError:
            return False, FRIENDLY_DB_ERROR
        log_operation("SET_ROLE", user.studentId, f"isAdmin={target}")
        return True, f"User {user.studentId} is now {'an administrator' if target else 'a regular user'}."

    def delete_user(self, student_id):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        try:
            if self.get_active_loan_count(user.studentId) > 0:
                return False, "This user still has books on loan. Ask them to return all books first."
            with db_manager.transaction() as conn:
                pending = conn.execute(
                    "SELECT BookId, BookingState FROM user_book "
                    "WHERE StudentId = ? AND BookingState > 0 ORDER BY BookingState DESC",
                    (user.studentId,),
                ).fetchall()
                for row in pending:
                    conn.execute(
                        "DELETE FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState = ?",
                        (user.studentId, row["BookId"], row["BookingState"]),
                    )
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BookingState > ?",
                        (row["BookId"], row["BookingState"]),
                    )
                    conn.execute(
                        "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?",
                        (row["BookId"],),
                    )
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (user.studentId,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (user.studentId,))
        except DatabaseError:
            return False, FRIENDLY_DB_ERROR
        log_operation("DELETE_USER", user.studentId, "user and circulation history deleted")
        return True, f"User {user.studentId} deleted successfully."

    def ensure_default_admin(self):
        """Create the default administrator if no administrator exists."""
        try:
            if self.count_admins() > 0:
                return False
            if self.get_user_by_id(DEFAULT_ADMIN_ID) is not None:
                db_manager.execute_update(
                    "UPDATE user SET IsAdmin = 1, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (DEFAULT_ADMIN_ID,),
                )
            else:
                db_manager.execute_update(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
        except DatabaseError:
            return False
        log_operation("BOOTSTRAP", DEFAULT_ADMIN_ID, "default administrator created")
        return True


user_service = UserService()
