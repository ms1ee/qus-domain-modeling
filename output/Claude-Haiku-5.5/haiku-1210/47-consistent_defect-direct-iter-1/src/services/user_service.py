"""User account management service."""

from utils.database import (
    BusinessRuleError,
    db_manager,
    perform_transaction,
    tx_exec,
    tx_one,
)
from utils.encrypt import encryptor
from utils.logger import get_current_operator, log_operation
from utils.validators import validator


def _text(value):
    return "" if value is None else str(value).strip()


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        sid = _text(student_id)
        name_text = _text(name)
        tel_text = _text(tel)
        password_text = "" if password is None else str(password)

        checks = [
            validator.validate_student_id(sid),
            validator.validate_name(name_text),
            validator.validate_password(password_text),
            validator.validate_tel(tel_text),
        ]
        for ok, message in checks:
            if not ok:
                return False, message

        def work(conn):
            if tx_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is not None:
                raise BusinessRuleError("This student ID is already registered.")
            tx_exec(
                conn,
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, name_text, encryptor.md5_hash(password_text), tel_text or None),
            )
            return True

        ok, result = perform_transaction(work)
        if not ok:
            return False, result
        log_operation("register_user", sid, "new account registered")
        return True, f"Registration successful! Welcome, {name_text}. Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        sid = _text(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
        )

    def update_user(self, student_id, name=None, tel=None, password=None):
        sid = _text(student_id)
        assignments = []
        params = []
        if name is not None:
            name_text = _text(name)
            ok, message = validator.validate_name(name_text)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(name_text)
        if tel is not None:
            tel_text = _text(tel)
            ok, message = validator.validate_tel(tel_text)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(tel_text or None)
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")

        def work(conn):
            if tx_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                raise BusinessRuleError("User not found.")
            tx_exec(
                conn,
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                params + [sid],
            )
            return True

        ok, result = perform_transaction(work)
        if not ok:
            return False, result
        log_operation("update_user", get_current_operator(), f"updated user {sid}")
        return True, f"User {sid} updated successfully."

    def set_user_role(self, student_id, is_admin):
        sid = _text(student_id)
        if sid and sid == get_current_operator():
            return False, "You cannot change your own role."

        def work(conn):
            if tx_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                raise BusinessRuleError("User not found.")
            tx_exec(
                conn,
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
            return True

        ok, result = perform_transaction(work)
        if not ok:
            return False, result
        log_operation("set_user_role", get_current_operator(), f"user {sid} admin={bool(is_admin)}")
        role = "an administrator" if is_admin else "a regular user"
        return True, f"User {sid} is now {role}."

    def delete_user(self, student_id):
        sid = _text(student_id)
        if sid and sid == get_current_operator():
            return False, "You cannot delete the account you are logged in with."

        def work(conn):
            if tx_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                raise BusinessRuleError("User not found.")
            active = tx_one(
                conn,
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                (sid,),
            )
            if active and active["c"]:
                raise BusinessRuleError("This user has active loans or reservations and cannot be deleted.")
            tx_exec(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
            tx_exec(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
            return True

        ok, result = perform_transaction(work)
        if not ok:
            return False, result
        log_operation("delete_user", get_current_operator(), f"deleted user {sid}")
        return True, f"User {sid} deleted."


user_service = UserService()
