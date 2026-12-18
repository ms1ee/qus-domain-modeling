"""User management: registration, queries, updates, privileges and deletion."""

from models.entities import User
from services.borrow_service import release_reservation_in_tx
from services.auth_service import auth_service
from services.errors import BusinessRuleError
from utils.database import DB_ERROR_MESSAGE, DatabaseError, db_manager, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


class UserService:
    @staticmethod
    def _count_admins(conn) -> int:
        return conn.execute("SELECT COUNT(*) FROM user WHERE IsAdmin = 1").fetchone()[0]

    def register_user(self, student_id, name, password, tel=None):
        sid = (student_id or "").strip()
        checks = [
            validator.validate_student_id(sid),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ]
        for ok, msg in checks:
            if not ok:
                return False, msg
        clean_name = name.strip()
        clean_tel = _clean(tel)
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone():
                    raise BusinessRuleError(f"Student ID '{sid}' is already registered.")
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, clean_name, encryptor.md5_hash(password), clean_tel),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("REGISTER", auth_service.operator_id(), f"student={sid} role=regular")
        return True, f"Registration successful. Student ID: {sid}."

    def get_user_by_id(self, student_id):
        sid = (student_id or "").strip()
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

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = (student_id or "").strip()
        fields = {}
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            fields["Name"] = name.strip()
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            fields["Password"] = encryptor.md5_hash(password)
        if tel is not None:
            if tel.strip() == "":
                fields["tel"] = None
            else:
                ok, msg = validator.validate_tel(tel)
                if not ok:
                    return False, msg
                fields["tel"] = tel.strip()
        if not fields:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise BusinessRuleError("User not found.")
                assignments = ", ".join(f"{column} = ?" for column in fields)
                params = list(fields.values()) + [sid]
                conn.execute(
                    f"UPDATE user SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    params,
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("UPDATE_USER", auth_service.operator_id(), f"student={sid} fields={list(fields)}")
        return True, "User information updated successfully."

    def set_privilege(self, student_id, is_admin: bool, operator_id=None):
        sid = (student_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if row is None:
                    raise BusinessRuleError("User not found.")
                if not is_admin:
                    if operator_id == sid:
                        raise BusinessRuleError("You cannot remove your own administrator privilege.")
                    if int(row["IsAdmin"] or 0) == 1 and self._count_admins(conn) <= 1:
                        raise BusinessRuleError("At least one administrator must remain in the system.")
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, sid),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        role = "administrator" if is_admin else "regular user"
        log_operation("SET_PRIVILEGE", operator_id or auth_service.operator_id(), f"student={sid} role={role}")
        return True, f"User {sid} is now a {role}."

    def delete_user(self, student_id, operator_id=None):
        sid = (student_id or "").strip()
        if operator_id is not None and sid == operator_id:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if row is None:
                    raise BusinessRuleError("User not found.")
                if int(row["IsAdmin"] or 0) == 1 and self._count_admins(conn) <= 1:
                    raise BusinessRuleError("The last administrator cannot be deleted.")
                active = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()[0]
                if active:
                    raise BusinessRuleError(f"Cannot delete: the user still has {active} unreturned book(s).")
                reserved = [
                    r["BookId"]
                    for r in conn.execute(
                        "SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0", (sid,)
                    ).fetchall()
                ]
                for book_id in reserved:
                    release_reservation_in_tx(conn, sid, book_id)
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("DELETE_USER", operator_id or auth_service.operator_id(), f"student={sid}")
        return True, f"User {sid} deleted successfully."


user_service = UserService()
