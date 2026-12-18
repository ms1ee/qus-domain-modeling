"""User account services: registration, lookup, maintenance, permissions and import/export."""
import csv

from services import io_utils
from services.auth_service import auth_service
from utils.database import DatabaseError, TransactionAbort, db_manager, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

USER_PUBLIC_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]


class UserService:
    """User CRUD and permission management. Permission checks happen in the menus."""

    @staticmethod
    def _query(sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_user_by_id(self, student_id):
        """Return the user record (without password hash) or None."""
        rows = self._query(
            f"SELECT {USER_PUBLIC_COLUMNS} FROM user WHERE StudentId = ?",
            ((student_id or "").strip(),),
        )
        return rows[0] if rows else None

    def get_all_users(self):
        """Return all user records (without password hashes)."""
        return self._query(f"SELECT {USER_PUBLIC_COLUMNS} FROM user ORDER BY StudentId")

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        student_id = (student_id or "").strip()
        name = (name or "").strip()
        tel = (tel or "").strip() or None
        for ok, message in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel or ""),
        ):
            if not ok:
                return False, message
        try:
            with db_manager.transaction() as cursor:
                if fetch_one(cursor, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)):
                    raise TransactionAbort(f"Student ID {student_id} is already registered.")
                cursor.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (student_id, name, encryptor.md5_hash(password), tel),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Registration failed because of a database error."
        log_operation("register_user", auth_service.current_actor(), f"student_id={student_id}")
        return True, f"Registration successful! Welcome, {name}. Your student ID is {student_id}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None keeps a field; '' clears the contact."""
        student_id = (student_id or "").strip()
        assignments, params = [], []
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(name.strip())
        if password not in (None, ""):
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(tel.strip() or None)
        if not assignments:
            return False, "No changes were specified."
        params.append(student_id)
        sql = f"UPDATE user SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?"
        try:
            updated = db_manager.execute_update(sql, params)
        except DatabaseError:
            return False, "Update failed because of a database error."
        if updated == 0:
            return False, f"Student ID {student_id} was not found."
        log_operation("update_user", auth_service.current_actor(), f"student_id={student_id} fields={len(assignments)}")
        return True, f"User {student_id} updated successfully."

    def set_admin_flag(self, student_id, is_admin):
        """Grant or revoke administrator rights. Returns (bool success, str message)."""
        student_id = (student_id or "").strip()
        try:
            updated = db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, student_id),
            )
        except DatabaseError:
            return False, "Permission change failed because of a database error."
        if updated == 0:
            return False, f"Student ID {student_id} was not found."
        log_operation(
            "set_permission", auth_service.current_actor(),
            f"student_id={student_id} is_admin={1 if is_admin else 0}",
        )
        role = "administrator" if is_admin else "regular user"
        return True, f"Permission updated: {student_id} is now a {role}."

    def delete_user(self, student_id):
        """Delete a user and their history. Refused while loans or reservations are active."""
        student_id = (student_id or "").strip()
        try:
            with db_manager.transaction() as cursor:
                if fetch_one(cursor, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)) is None:
                    raise TransactionAbort(f"Student ID {student_id} was not found.")
                busy = fetch_one(
                    cursor,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (student_id,),
                )
                if int(busy["cnt"]) > 0:
                    raise TransactionAbort(
                        "This user has unreturned books or active reservations and cannot be deleted."
                    )
                cursor.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                cursor.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("delete_user", auth_service.current_actor(), f"student_id={student_id}")
        return True, f"User {student_id} has been deleted."

    def export_users(self, path):
        """Export users to a .csv or .json file (password hashes are never exported)."""
        fmt = io_utils.detect_format(path)
        if fmt is None:
            return False, "Unsupported file type. Use a .csv or .json file name."
        rows = self._query(f"SELECT {USER_PUBLIC_COLUMNS} FROM user ORDER BY StudentId")
        try:
            count = io_utils.write_records(path, rows, USER_EXPORT_FIELDS, fmt)
        except OSError as exc:
            log_error("export_users", f"{path}: {exc}")
            return False, f"Cannot write the file: {exc.strerror or exc}"
        log_operation("export_users", auth_service.current_actor(), f"{count} records to {path}")
        return True, f"Exported {count} user record(s) to {path} (passwords are not exported)."

    def import_users(self, path):
        """Import users from a .csv or .json file. Passwords in the file are hashed on import."""
        try:
            records = io_utils.read_records(path)
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import_users", f"{path}: {exc}")
            return False, f"Cannot read the file: {exc}"
        added, errors = 0, []
        for index, record in enumerate(records, start=1):
            student_id = io_utils.pick_field(record, "StudentId", "student_id", "id")
            name = io_utils.pick_field(record, "Name", "name")
            password = io_utils.pick_field(record, "Password", "password")
            tel = io_utils.pick_field(record, "tel", "contact", "phone")
            if not (student_id and name and password):
                errors.append(f"Record {index}: missing StudentId, Name or Password")
                continue
            ok, message = self.register_user(student_id, name, password, tel)
            if not ok:
                errors.append(f"Record {index} ({student_id}): {message}")
                continue
            flag = io_utils.pick_field(record, "IsAdmin", "is_admin")
            if flag and flag.lower() in ("1", "true", "yes", "y"):
                self.set_admin_flag(student_id, True)
            added += 1
        return True, io_utils.summarize_import("user(s)", added, errors)


user_service = UserService()
