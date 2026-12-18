"""User account management: registration, queries, updates and deletion."""
from models.user import User
from utils.database import (
    DB_ERROR_MESSAGE,
    BusinessError,
    DatabaseError,
    db_manager,
    escape_like,
)
from utils.encrypt import encryptor
from utils.logger import log_operation, log_system_event
from utils.validators import first_error, validator
from config.settings import (
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
)


def _text(value) -> str:
    return "" if value is None else str(value).strip()


class UserService:
    """Business operations on user accounts."""

    def get_user_by_id(self, student_id):
        sid = _text(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self) -> list:
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def search_users(self, keyword) -> list:
        kw = _text(keyword)
        if first_error([validator.validate_search_keyword(kw)]):
            return []
        pattern = f"%{escape_like(kw)}%"
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM user WHERE StudentId LIKE ? ESCAPE '\\' "
                "OR Name LIKE ? ESCAPE '\\' ORDER BY StudentId",
                (pattern, pattern),
            )
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def count_users(self) -> int:
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS total FROM user")[0]["total"])
        except DatabaseError:
            return 0

    def register_user(self, student_id, name, password, tel=None):
        sid = _text(student_id)
        uname = _text(name)
        contact = _text(tel) or None
        error = first_error([
            validator.validate_student_id(sid),
            validator.validate_name(uname),
            validator.validate_password(password),
            validator.validate_tel(contact or ""),
        ])
        if error:
            return False, error
        password_hash = encryptor.md5_hash(password)
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone():
                    raise BusinessError(f"Student ID '{sid}' is already registered.")
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, uname, password_hash, contact),
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("REGISTER", sid, f"name={uname}")
        return True, f"Registration successful! Welcome, {uname}. Your student ID is {sid}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = _text(student_id)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    raise BusinessError("User not found.")
                new_name = row["Name"]
                new_password = row["Password"]
                new_tel = row["tel"]
                if name is not None:
                    ok, message = validator.validate_name(name)
                    if not ok:
                        raise BusinessError(message)
                    new_name = _text(name)
                if password is not None:
                    ok, message = validator.validate_password(password)
                    if not ok:
                        raise BusinessError(message)
                    new_password = encryptor.md5_hash(password)
                if tel is not None:
                    contact = _text(tel)
                    ok, message = validator.validate_tel(contact)
                    if not ok:
                        raise BusinessError(message)
                    new_tel = contact or None
                conn.execute(
                    "UPDATE user SET Name = ?, Password = ?, tel = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ?",
                    (new_name, new_password, new_tel, sid),
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("USER_UPDATE", sid, "profile updated")
        return True, "User information updated successfully."

    def set_admin_flag(self, student_id, is_admin: bool, acting_student_id=None):
        sid = _text(student_id)
        target = 1 if is_admin else 0
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    raise BusinessError("User not found.")
                current = int(row["IsAdmin"] or 0)
                if current == target:
                    raise BusinessError("The user already has this permission level.")
                if target == 0:
                    if acting_student_id is not None and acting_student_id == sid:
                        raise BusinessError("You cannot remove your own administrator privilege.")
                    total = conn.execute(
                        "SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1").fetchone()["total"]
                    if total <= 1:
                        raise BusinessError("At least one administrator must remain in the system.")
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (target, sid),
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        role = "Administrator" if target else "Regular user"
        log_operation("PERMISSION_CHANGE", acting_student_id or "system", f"user={sid} role={role}")
        return True, f"Permission level of '{sid}' changed to {role}."

    def delete_user(self, student_id, acting_student_id=None):
        sid = _text(student_id)
        if acting_student_id is not None and acting_student_id == sid:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    raise BusinessError("User not found.")
                active = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                ).fetchone()["total"]
                if active > 0:
                    raise BusinessError("This user has active loans or reservations and cannot be deleted.")
                if int(row["IsAdmin"] or 0) == 1:
                    total = conn.execute(
                        "SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1").fetchone()["total"]
                    if total <= 1:
                        raise BusinessError("The last administrator cannot be deleted.")
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("USER_DELETE", acting_student_id or "system", f"user={sid}")
        return True, f"User '{sid}' has been deleted."

    def ensure_default_admin(self):
        """Make sure at least one administrator exists (creates a default one if needed)."""
        try:
            total = db_manager.execute_query(
                "SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")[0]["total"]
            if total > 0:
                return True, ""
            with db_manager.transaction() as conn:
                existing = conn.execute(
                    "SELECT 1 FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,)).fetchone()
                if existing:
                    conn.execute(
                        "UPDATE user SET IsAdmin = 1, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                        (DEFAULT_ADMIN_ID,),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                        (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                    )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_system_event("DEFAULT_ADMIN", f"administrator '{DEFAULT_ADMIN_ID}' ready")
        return True, (f"Default administrator account created: ID '{DEFAULT_ADMIN_ID}', "
                      f"password '{DEFAULT_ADMIN_PASSWORD}'. Please change the password.")


user_service = UserService()
