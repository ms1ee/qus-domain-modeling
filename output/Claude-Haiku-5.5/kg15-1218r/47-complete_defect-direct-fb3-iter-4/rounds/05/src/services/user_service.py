"""User management: registration, queries, updates, privilege settings, and import/export."""
import re

from utils.database import db_manager
from utils.encrypt import encryptor
from utils.errors import BusinessError
from utils.file_io import default_export_path, load_records, write_csv
from utils.logger import log_operation
from utils.validators import validator

_MD5_RE = re.compile(r"[0-9a-f]{32}")
_TRUE_VALUES = {"1", "true", "yes", "y", "admin", "administrator"}
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]


def _text(value):
    if value is None:
        return None
    return str(value).strip()


def _pick(record, *keys):
    for key in keys:
        value = record.get(key)
        if value is not None and value != "":
            return value
    return None


def _operator():
    from services.auth_service import auth_service  # lazy import avoids circular dependency
    return auth_service.current_student_id() or "system"


class UserService:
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

    def count_users(self):
        return db_manager.fetch_scalar("SELECT COUNT(*) FROM user")

    def count_admins(self):
        return db_manager.fetch_scalar("SELECT COUNT(*) FROM user WHERE IsAdmin = 1")

    def register_user(self, student_id, name, password, tel=None):
        sid = _text(student_id) or ""
        name = _text(name) or ""
        tel = _text(tel) or None

        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message
        ok, message = validator.validate_name(name)
        if not ok:
            return False, message
        ok, message = validator.validate_password(password)
        if not ok:
            return False, message
        if tel is not None:
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."

        ok = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (sid, name, encryptor.md5_hash(password), tel),
        )
        if not ok:
            return False, "Registration failed due to a database error. Please try again."
        log_operation("register", sid, f"name={name}")
        return True, f"Registration successful! Welcome, {name} (student ID: {sid})."

    def update_user(self, student_id, name=None, tel=None, password=None):
        sid = _text(student_id) or ""
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params, changed = [], [], []
        if name is not None:
            value = _text(name)
            ok, message = validator.validate_name(value)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(value)
            changed.append("name")
        if tel is not None:
            value = _text(tel)
            if value:
                ok, message = validator.validate_tel(value)
                if not ok:
                    return False, message
            assignments.append("tel = ?")
            params.append(value or None)
            changed.append("tel")
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        sql = "UPDATE user SET " + ", ".join(assignments) + " WHERE StudentId = ?"
        if not db_manager.execute_update(sql, params):
            return False, "Update failed due to a database error."
        log_operation("update_user", _operator(), f"user={sid} fields={','.join(changed)}")
        return True, f"User '{sid}' updated successfully."

    def delete_user(self, student_id):
        sid = _text(student_id) or ""
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if int(user["IsAdmin"] or 0) == 1 and self.count_admins() <= 1:
            return False, "Cannot delete the last administrator."
        active = db_manager.fetch_scalar(
            "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
            (sid,),
        )
        if active > 0:
            return False, "This user still has borrowed books or active reservations. They must return/cancel them first."
        if not db_manager.execute_update("DELETE FROM user WHERE StudentId = ?", (sid,)):
            return False, "Deletion failed due to a database error."
        log_operation("delete_user", _operator(), f"deleted={sid}")
        return True, f"User '{sid}' and related circulation records were deleted."

    def set_privilege(self, student_id, is_admin):
        sid = _text(student_id) or ""
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        new_flag = 1 if is_admin else 0
        current_flag = int(user["IsAdmin"] or 0)
        role_name = "administrator" if new_flag else "regular user"
        if current_flag == new_flag:
            return True, f"User '{sid}' is already a {role_name}."
        if current_flag == 1 and new_flag == 0 and self.count_admins() <= 1:
            return False, "At least one administrator must remain in the system."
        if not db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (new_flag, sid),
        ):
            return False, "Privilege update failed due to a database error."
        log_operation("set_privilege", _operator(), f"user={sid} role={role_name}")
        return True, f"User '{sid}' is now a {role_name}."

    def export_users_csv(self, file_path=None):
        """Export all user data as CSV. Returns the file path, or None on failure."""
        path = file_path or default_export_path("users", "csv")
        if write_csv(self.get_all_users(), USER_EXPORT_FIELDS, path):
            log_operation("export_users", _operator(), f"file={path}")
            return path
        return None

    def import_users(self, file_path):
        """Import users from a JSON or CSV file. Returns (success, summary)."""
        records, info = load_records(file_path)
        if records is None:
            return False, info
        added, skipped, issues = 0, 0, []
        for index, record in enumerate(records, start=1):
            sid = _text(_pick(record, "StudentId", "student_id", "studentid", "id")) or ""
            name = _text(_pick(record, "Name", "name")) or ""
            password = _pick(record, "Password", "password")
            password = "" if password is None else str(password)
            tel = _text(_pick(record, "tel", "Tel", "contact"))
            admin_raw = _pick(record, "IsAdmin", "is_admin", "admin")

            ok, message = validator.validate_student_id(sid)
            if not ok:
                skipped += 1
                issues.append(f"record {index}: {message}")
                continue
            ok, message = validator.validate_name(name)
            if not ok:
                skipped += 1
                issues.append(f"record {index}: {message}")
                continue
            ok, message = validator.validate_password(password)
            if not ok:
                skipped += 1
                issues.append(f"record {index}: {message}")
                continue
            if tel:
                ok, message = validator.validate_tel(tel)
                if not ok:
                    skipped += 1
                    issues.append(f"record {index}: {message}")
                    continue
            if self.get_user_by_id(sid) is not None:
                skipped += 1
                issues.append(f"record {index}: student ID '{sid}' already exists")
                continue

            # Passwords already stored as 32-char MD5 hashes are kept; plaintext is hashed.
            stored = password if _MD5_RE.fullmatch(password) else encryptor.md5_hash(password)
            is_admin = 1 if str(admin_raw).strip().lower() in _TRUE_VALUES else 0
            if db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, name, stored, is_admin, tel or None),
            ):
                added += 1
            else:
                skipped += 1
                issues.append(f"record {index}: database error")

        log_operation("import_users", _operator(), f"file={file_path} added={added} skipped={skipped}")
        summary = f"Import finished: {added} user(s) added, {skipped} skipped."
        if issues:
            summary += " Issues: " + "; ".join(issues[:3])
        return added > 0, summary


user_service = UserService()
