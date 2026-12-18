"""User account management: registration, lookup, updates, permission levels, deletion and import/export."""
from services.context import current_actor
from services.reservation_queue import cancel_reservation, count_user_loans
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.file_io import read_records, write_csv
from utils.logger import log_error, log_operation
from utils.validators import clean_optional, validator

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]


def _truthy(value):
    return str(value if value is not None else "").strip().lower() in ("1", "true", "yes", "y", "admin")


class UserService:
    """Business operations on user accounts."""

    @staticmethod
    def _query(sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def register_user(self, student_id, name, password, tel=None, is_admin=0):
        """Register a new account. Passwords are stored as MD5 hashes."""
        for ok, error in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ):
            if not ok:
                return False, error
        sid = str(student_id).strip()
        exists = False
        try:
            with db_manager.transaction() as cur:
                cur.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,))
                if cur.fetchone():
                    exists = True
                else:
                    cur.execute(
                        "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                        (sid, str(name).strip(), encryptor.md5_hash(password),
                         1 if int(is_admin or 0) else 0, clean_optional(tel)),
                    )
        except DatabaseError:
            return False, "Registration failed because of a database error."
        if exists:
            return False, "This student ID is already registered."
        log_operation("register user", current_actor(), f"student={sid} admin={bool(int(is_admin or 0))}")
        return True, f"Registration successful! Welcome, {str(name).strip()}. Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        if student_id is None:
            return None
        rows = self._query("SELECT * FROM user WHERE StudentId = ?", (str(student_id).strip(),))
        return rows[0] if rows else None

    def get_all_users(self):
        return self._query("SELECT * FROM user ORDER BY StudentId")

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update profile fields. None means unchanged; an empty string clears optional fields (tel)."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        sid = user["StudentId"]
        assignments, params = [], []
        if name is not None:
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(name.strip())
        if tel is not None:
            ok, error = validator.validate_tel(tel)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(clean_optional(tel))
        if password is not None:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", params)
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("update user", current_actor(), f"student={sid} fields={len(assignments) - 1}")
        return True, "User information updated successfully."

    def set_admin_role(self, student_id, is_admin):
        """Change the permission level of a user."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        sid = user["StudentId"]
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DatabaseError:
            return False, "Could not change the permission level due to a database error."
        role = "administrator" if is_admin else "regular user"
        log_operation("change permission", current_actor(), f"student={sid} role={role}")
        return True, f"Permission level of {sid} changed to {role}."

    def delete_user(self, student_id):
        """Delete a user. Users with active loans cannot be deleted."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        sid = user["StudentId"]
        error = None
        try:
            with db_manager.transaction() as cur:
                if count_user_loans(cur, sid) > 0:
                    error = "This user still has books on loan. Ask them to return all books first."
                else:
                    cur.execute("SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0", (sid,))
                    queued_books = [row["BookId"] for row in cur.fetchall()]
                    for book_id in queued_books:
                        cancel_reservation(cur, sid, book_id)
                    cur.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                    cur.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        if error:
            return False, error
        log_operation("delete user", current_actor(), f"student={sid}")
        return True, f"User {sid} has been deleted."

    def export_users(self, path):
        """Export user data (without password hashes) as CSV."""
        rows = self.get_all_users()
        log_operation("export users", current_actor(), f"path={path}")
        return write_csv(path, rows, USER_EXPORT_FIELDS)

    def import_users(self, path):
        """Import users from a JSON or CSV file. Passwords in the file are plain text and are hashed."""
        records, error = read_records(path)
        if records is None:
            return False, error
        added = skipped = 0
        errors = []
        for index, rec in enumerate(records, start=1):
            sid = rec.get("StudentId") or rec.get("student_id")
            name = rec.get("Name") or rec.get("name")
            password = rec.get("Password") or rec.get("password")
            tel = rec.get("tel") or rec.get("Tel") or rec.get("contact")
            is_admin = _truthy(rec.get("IsAdmin") or rec.get("is_admin"))
            if not password:
                errors.append(f"record {index}: missing password")
                continue
            if self.get_user_by_id(sid):
                skipped += 1
                continue
            ok, message = self.register_user(sid, name, password, tel, is_admin=1 if is_admin else 0)
            if ok:
                added += 1
            else:
                errors.append(f"record {index}: {message}")
        summary = f"Imported {added} user(s); skipped {skipped} existing; {len(errors)} error(s)."
        if errors:
            summary += " First errors: " + "; ".join(errors[:3])
        log_operation("import users", current_actor(), f"path={path} added={added}")
        return len(errors) == 0, summary


user_service = UserService()
