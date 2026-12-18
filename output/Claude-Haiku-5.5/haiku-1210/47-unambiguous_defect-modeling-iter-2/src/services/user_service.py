"""User account management: registration, CRUD, roles, and import/export."""
from config import settings
from models.entities import User
from utils import file_io
from utils.database import db_manager, DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation, log_error
from utils.validators import validator


def _text(value) -> str:
    return "" if value is None else str(value).strip()


class UserService:
    """Business logic for user accounts."""

    def _create_user(self, student_id, name, password, tel=None, is_admin=0):
        """Validate and insert a user. Returns (success, student_id_or_error_message)."""
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_name(name)
        if not ok:
            return False, error
        ok, error = validator.validate_password(password)
        if not ok:
            return False, error
        ok, error = validator.validate_contact(tel)
        if not ok:
            return False, error
        if int(is_admin) not in (0, 1):
            return False, "Administrator flag must be 0 (regular user) or 1 (administrator)."
        sid = _text(student_id)
        name_clean = _text(name)
        tel_clean = _text(tel) or None
        try:
            with db_manager.transaction() as conn:
                if db_manager.tx_query(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, f"Student ID '{sid}' already exists."
                db_manager.tx_update(
                    conn,
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    (sid, name_clean, encryptor.md5_hash(password), int(is_admin), tel_clean),
                )
        except DatabaseError as exc:
            return False, f"Could not save the user: {exc}"
        return True, sid

    def register_user(self, student_id, name, password, tel=None):
        """Self-service registration of a regular user."""
        ok, result = self._create_user(student_id, name, password, tel, is_admin=0)
        if not ok:
            return False, result
        log_operation("register", result, "New regular user registered")
        return True, (f"Registration successful! Welcome, {_text(name)}. "
                      f"Your student ID is {result}.")

    def add_user(self, student_id, name, password, tel=None, is_admin=0):
        """Administrator-created account with an explicit role."""
        ok, result = self._create_user(student_id, name, password, tel, is_admin=is_admin)
        if not ok:
            return False, result
        role = "administrator" if int(is_admin) == 1 else "regular user"
        log_operation("add_user", result, f"Created {role} account")
        return True, f"User '{result}' created successfully as {role}."

    def get_user_by_id(self, student_id):
        sid = _text(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def count_admins(self) -> int:
        return db_manager.execute_query(
            "SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")[0]["total"]

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update profile fields. None keeps a field; tel='' clears the contact."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None and _text(name):
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(_text(name))
        if tel is not None:
            if _text(tel) == "":
                assignments.append("tel = NULL")
            else:
                ok, error = validator.validate_contact(tel)
                if not ok:
                    return False, error
                assignments.append("tel = ?")
                params.append(_text(tel))
        if password is not None:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were specified."
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                tuple(params) + (user.student_id,),
            )
        except DatabaseError as exc:
            return False, f"Update failed: {exc}"
        log_operation("update_user", user.student_id, "Profile updated")
        return True, f"User '{user.student_id}' updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Change a user's privilege level (1 = administrator, 0 = regular user)."""
        if int(is_admin) not in (0, 1):
            return False, "Role must be 0 (regular user) or 1 (administrator)."
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        if user.is_administrator == bool(int(is_admin)):
            return True, f"User '{user.student_id}' already has this role."
        if user.is_administrator and self.count_admins() <= 1:
            return False, "Cannot remove the last administrator."
        try:
            db_manager.execute_update("UPDATE user SET IsAdmin = ? WHERE StudentId = ?",
                                      (int(is_admin), user.student_id))
        except DatabaseError as exc:
            return False, f"Permission change failed: {exc}"
        log_operation("set_role", user.student_id, f"IsAdmin set to {int(is_admin)}")
        return True, f"Permission updated: '{user.student_id}' is now {'an administrator' if is_admin else 'a regular user'}."

    def delete_user(self, student_id):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                pending = db_manager.tx_query(
                    conn,
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (user.student_id,),
                )[0]["total"]
                if pending:
                    return False, ("This user still has borrowed books or active reservations. "
                                   "They must be cleared before deletion.")
                if user.is_administrator and self.count_admins() <= 1:
                    return False, "Cannot delete the last administrator."
                db_manager.tx_update(conn, "DELETE FROM user_book WHERE StudentId = ?", (user.student_id,))
                db_manager.tx_update(conn, "DELETE FROM user WHERE StudentId = ?", (user.student_id,))
        except DatabaseError as exc:
            return False, f"Deletion failed: {exc}"
        log_operation("delete_user", user.student_id, "User account deleted")
        return True, f"User '{user.student_id}' has been deleted."

    def export_users_csv(self, file_path=None):
        """Export user data (without password hashes) to CSV. Returns the file path or None."""
        try:
            users = self.get_all_users()
            path = file_path or file_io.default_export_path("users", "csv")
            rows = [{
                "StudentId": u.student_id,
                "Name": u.name,
                "IsAdmin": u.is_admin,
                "tel": u.tel or "",
                "CreateTime": u.create_time or "",
                "UpdateTime": u.update_time or "",
            } for u in users]
            file_io.write_csv(path, ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"], rows)
            log_operation("export_users", None, f"Exported {len(rows)} users to {path}")
            return path
        except (OSError, DatabaseError) as exc:
            log_error("export_users", str(exc))
            return None

    def import_users(self, file_path):
        """Import users from JSON or CSV. Returns (success, summary)."""
        try:
            records = file_io.load_records(file_path)
        except (OSError, ValueError) as exc:
            log_error("import_users", str(exc))
            return False, f"Cannot read the file: {exc}"
        if not records:
            return False, "The file contains no records."
        created = skipped = failed = 0
        for record in records:
            sid = file_io.pick(record, "student_id", "StudentId", "studentId", "id", "ID")
            name = file_io.pick(record, "name", "Name")
            password = file_io.pick(record, "password", "Password")
            tel = file_io.pick(record, "tel", "Tel", "phone", "contact")
            admin_raw = file_io.pick(record, "is_admin", "IsAdmin", "isAdmin", "admin", default=0)
            is_admin = 1 if str(admin_raw).strip().lower() in ("1", "true", "yes") else 0
            if sid is None or name is None or password is None:
                failed += 1
                continue
            ok, message = self._create_user(str(sid), str(name), str(password),
                                            None if tel is None else str(tel), is_admin)
            if ok:
                created += 1
            elif "already exists" in message:
                skipped += 1
            else:
                failed += 1
        log_operation("import_users", None, f"created={created} skipped={skipped} failed={failed}")
        return True, f"Import finished: {created} created, {skipped} skipped (already exist), {failed} failed."


user_service = UserService()
