"""User management: registration, profile updates, roles, import and export."""

import os
from datetime import datetime

from config.settings import FILE_PATHS
from models.user import User
from services.auth_service import current_operator
from utils.database import DB_ERROR_MESSAGE, BusinessRuleError, db_manager, safe_operation
from utils.encrypt import encryptor
from utils.file_io import load_records, write_csv
from utils.logger import log_error, log_operation
from utils.validators import validator


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _is_truthy(value) -> bool:
    if value is None:
        return False
    return str(value).strip().lower() in ("1", "true", "yes", "y")


def _admin_count(conn) -> int:
    return int(conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"])


class UserService:
    def get_user_by_id(self, student_id) -> User | None:
        sid = _clean(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self) -> list[User]:
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def count_users(self) -> int:
        rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM user")
        return int(rows[0]["total"]) if rows else 0

    @safe_operation("register_user", (False, DB_ERROR_MESSAGE))
    def register_user(self, student_id, name, password, tel=None) -> tuple[bool, str]:
        sid = _clean(student_id) or ""
        name_value = _clean(name)
        tel_value = _clean(tel)
        for ok, msg in (
            validator.validate_student_id(sid),
            validator.validate_name(name_value),
            validator.validate_password(password),
            validator.validate_tel(tel_value),
        ):
            if not ok:
                return False, msg
        with db_manager.transaction() as conn:
            if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is not None:
                raise BusinessRuleError(f"Student ID '{sid}' is already registered.")
            conn.execute(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, name_value, encryptor.md5_hash(password), tel_value),
            )
        log_operation("REGISTER", current_operator(), f"new user={sid}")
        return True, f"Registration successful! Your student ID is {sid}."

    @safe_operation("update_user", (False, DB_ERROR_MESSAGE))
    def update_user(self, student_id, name=None, password=None, tel=None) -> tuple[bool, str]:
        sid = _clean(student_id) or ""
        assignments: list[str] = []
        params: list = []
        if name is not None:
            name_value = _clean(name)
            ok, msg = validator.validate_name(name_value)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(name_value)
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            tel_value = _clean(tel)
            ok, msg = validator.validate_tel(tel_value)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(tel_value)
        if not assignments:
            return False, "No changes were provided."
        with db_manager.transaction() as conn:
            if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                raise BusinessRuleError(f"Student ID '{sid}' does not exist.")
            assignments.append("UpdateTime = CURRENT_TIMESTAMP")
            conn.execute(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                (*params, sid),
            )
        log_operation("UPDATE_USER", current_operator(), f"target={sid}")
        return True, "User information updated successfully."

    @safe_operation("delete_user", (False, DB_ERROR_MESSAGE))
    def delete_user(self, student_id) -> tuple[bool, str]:
        sid = _clean(student_id) or ""
        with db_manager.transaction() as conn:
            row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
            if row is None:
                raise BusinessRuleError(f"Student ID '{sid}' does not exist.")
            active = conn.execute(
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                "AND (BorrowState = 1 OR (BookingState > 0 AND ReturnTime IS NULL))",
                (sid,),
            ).fetchone()["c"]
            if active:
                raise BusinessRuleError("User cannot be deleted while they have active loans or reservations.")
            if int(row["IsAdmin"] or 0) == 1 and _admin_count(conn) <= 1:
                raise BusinessRuleError("The last administrator account cannot be deleted.")
            conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
            conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        log_operation("DELETE_USER", current_operator(), f"deleted user={sid}")
        return True, f"User '{sid}' was deleted."

    @safe_operation("set_admin_role", (False, DB_ERROR_MESSAGE))
    def set_admin_role(self, student_id, is_admin: bool) -> tuple[bool, str]:
        sid = _clean(student_id) or ""
        target = 1 if is_admin else 0
        with db_manager.transaction() as conn:
            row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
            if row is None:
                raise BusinessRuleError(f"Student ID '{sid}' does not exist.")
            if int(row["IsAdmin"] or 0) == target:
                role = "Administrator" if target else "Regular User"
                raise BusinessRuleError(f"User '{sid}' is already a {role}.")
            if target == 0 and _admin_count(conn) <= 1:
                raise BusinessRuleError("Cannot remove the role of the last administrator.")
            conn.execute(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (target, sid),
            )
        role_text = "Administrator" if target else "Regular User"
        log_operation("SET_ROLE", current_operator(), f"target={sid} role={role_text}")
        return True, f"User '{sid}' is now a {role_text}."

    def export_users_csv(self, file_path=None) -> tuple[bool, str]:
        """Export user data to CSV (password hashes are intentionally excluded)."""
        users = self.get_all_users()
        if file_path:
            path = file_path
        else:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(FILE_PATHS["export_dir"], f"users_{stamp}.csv")
        rows = [
            {
                "StudentId": user.student_id,
                "Name": user.name,
                "IsAdmin": user.is_admin,
                "tel": user.tel or "",
                "CreateTime": user.create_time or "",
            }
            for user in users
        ]
        try:
            write_csv(path, rows, ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"])
        except OSError as exc:
            log_error("export_users_csv", str(exc))
            return False, f"Could not write file '{path}': {exc.strerror or exc}"
        log_operation("EXPORT_USERS", current_operator(), f"{len(rows)} users to {path}")
        return True, f"Exported {len(rows)} user(s) to {path}."

    def import_users(self, file_path) -> tuple[bool, str]:
        """Import users from a JSON or CSV file. Passwords in the file are treated as plain text."""
        try:
            records = load_records(file_path)
        except (OSError, ValueError) as exc:
            log_error("import_users", str(exc))
            return False, f"Could not read '{file_path}': {exc}"
        imported = 0
        errors: list[str] = []
        for index, record in enumerate(records, start=1):
            sid = _clean(record.get("student_id"))
            name = _clean(record.get("name"))
            password = _clean(record.get("password"))
            if not (sid and name and password):
                errors.append(f"record {index}: missing student_id, name or password")
                continue
            ok, msg = self.register_user(sid, name, password, _clean(record.get("tel")))
            if not ok:
                errors.append(f"record {index}: {msg}")
                continue
            imported += 1
            if _is_truthy(record.get("is_admin")):
                self.set_admin_role(sid, True)
        summary = f"Imported {imported} user(s), skipped {len(errors)}."
        if errors:
            summary += " First issues: " + "; ".join(errors[:5])
        log_operation("IMPORT_USERS", current_operator(), summary)
        return True, summary


user_service = UserService()
