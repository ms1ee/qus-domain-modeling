"""User account management: registration, CRUD, permissions and import/export."""
from utils.database import db_manager, DatabaseError
from utils.encrypt import encryptor
from utils.file_io import pick_field, read_records, write_records
from utils.logger import log_operation
from utils.validators import validator

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]


def _norm(value):
    return "" if value is None else str(value).strip()


class UserService:
    def get_user_by_id(self, student_id):
        sid = _norm(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId")

    def count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        return int(rows[0]["c"]) if rows else 0

    def register_user(self, student_id, name, password, tel=None):
        sid = _norm(student_id)
        name_text = _norm(name)
        contact = _norm(tel)
        for ok, msg in (validator.validate_student_id(sid),
                        validator.validate_name(name_text),
                        validator.validate_password(password),
                        validator.validate_contact(contact)):
            if not ok:
                return False, msg
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, name_text, encryptor.md5_hash(password), contact or None))
        except DatabaseError as exc:
            return False, f"Registration failed: {exc}"
        log_operation("register", sid, "New user registered")
        return True, f"Registration successful! Welcome, {name_text}. Your student ID is {sid}."

    def update_user(self, student_id, name=None, tel=None, password=None):
        sid = _norm(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(_norm(name))
        if tel:
            ok, msg = validator.validate_contact(tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(_norm(tel))
        if password:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were specified."
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP "
                f"WHERE StudentId = ?", tuple(params))
        except DatabaseError as exc:
            return False, f"Update failed: {exc}"
        log_operation("update_user", sid, "Profile information updated")
        return True, "User information updated successfully."

    def set_admin_flag(self, student_id, is_admin):
        sid = _norm(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if not is_admin and user["IsAdmin"] == 1 and self.count_admins() <= 1:
            return False, "Cannot remove the last administrator."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid))
        except DatabaseError as exc:
            return False, f"Permission change failed: {exc}"
        role = "administrator" if is_admin else "regular user"
        log_operation("change_permission", sid, f"Role set to {role}")
        return True, f"Permission of {sid} changed to {role}."

    def delete_user(self, student_id):
        sid = _norm(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as tx:
                active = tx.query("SELECT COUNT(*) AS c FROM user_book "
                                  "WHERE StudentId = ? AND BorrowState = 1", (sid,))[0]["c"]
                if active:
                    return False, f"Cannot delete: the user still has {active} book(s) on loan."
                if user["IsAdmin"] == 1:
                    admins = tx.query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]
                    if admins <= 1:
                        return False, "Cannot delete the last administrator."
                reservations = tx.query("SELECT BookId FROM user_book "
                                        "WHERE StudentId = ? AND BookingState > 0", (sid,))
                for item in reservations:
                    tx.update("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?",
                              (item["BookId"],))
                tx.update("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                tx.update("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            return False, f"Deletion failed: {exc}"
        log_operation("delete_user", sid, "User account deleted")
        return True, f"User {sid} deleted successfully."

    def export_users(self, path):
        records = self.get_all_users()
        if write_records(path, USER_EXPORT_FIELDS, records):
            log_operation("export_users", "system", f"Exported {len(records)} users to {path}")
            return True, f"Exported {len(records)} user(s) to {path}. Passwords are not exported."
        return False, "Export failed. See the messages above."

    def import_users(self, path):
        records = read_records(path)
        if records is None:
            return False, "Import failed: the file could not be read."
        added, errors = 0, []
        for index, rec in enumerate(records, start=1):
            student_id = pick_field(rec, "StudentId", "student_id", "id")
            name = pick_field(rec, "Name", "name")
            password = pick_field(rec, "Password", "password")
            contact = pick_field(rec, "tel", "contact", "phone")
            admin_text = pick_field(rec, "IsAdmin", "is_admin", "admin").lower()
            ok, msg = self.register_user(student_id, name, password, contact or None)
            if not ok:
                errors.append(f"Record {index}: {msg}")
                continue
            added += 1
            if admin_text in ("1", "true", "yes", "y", "admin"):
                self.set_admin_flag(student_id, True)
        summary = f"Import finished: {added} added, {len(errors)} skipped."
        if errors:
            summary += " First problems: " + "; ".join(errors[:5])
        log_operation("import_users", "system", f"Imported from {path}: {added} added")
        return True, summary


user_service = UserService()
