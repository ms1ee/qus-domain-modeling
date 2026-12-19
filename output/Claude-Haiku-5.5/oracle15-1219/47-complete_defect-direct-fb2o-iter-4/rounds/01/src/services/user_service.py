"""User management service: registration, authentication, CRUD and privilege levels."""
from models.entities import User
from utils.database import BusinessError, DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.import_export import file_exchange, normalize_record, pick
from utils.logger import log_error, log_operation
from utils.validators import validator

DEFAULT_IMPORT_PASSWORD = "changeme123"


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


class UserService:
    # ----- queries ----------------------------------------------------------
    def get_user_by_id(self, student_id):
        sid = str(student_id or "").strip()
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
        return [User.from_row(row) for row in rows]

    def get_user_count(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS value FROM user")
            return int(rows[0]["value"])
        except DatabaseError:
            return 0

    def authenticate(self, student_id, password):
        """Return the User if the MD5 hash of the password matches, otherwise None."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return None
        if user.password == encryptor.md5_hash(password):
            return user
        return None

    # ----- commands ---------------------------------------------------------
    def _validate_fields(self, student_id, name, password, tel):
        checks = [
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_contact(tel),
        ]
        for ok, message in checks:
            if not ok:
                return False, message
        return True, ""

    def _insert_user(self, sid, name, password, tel, is_admin):
        db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
            (sid, name.strip(), encryptor.md5_hash(password), 1 if is_admin else 0, _clean(tel)),
        )

    def register_user(self, student_id, name, password, tel=None):
        ok, message = self._validate_fields(student_id, name, password, tel)
        if not ok:
            return False, message
        sid = student_id.strip()
        try:
            if self.get_user_by_id(sid) is not None:
                return False, f"Student ID '{sid}' already exists."
            self._insert_user(sid, name, password, tel, is_admin=False)
        except DatabaseError:
            return False, "Registration failed due to a database error. Please try again."
        log_operation("REGISTER", sid, "regular user registered")
        return True, f"Registration successful! Welcome, {name.strip()} (Student ID: {sid})."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update fields that are not None. An empty tel string clears the contact."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(name.strip())
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, message = validator.validate_contact(tel)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(_clean(tel))
        if not assignments:
            return False, "Nothing to update."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(user.student_id)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
            )
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("USER_UPDATE", user.student_id, "user information updated")
        return True, "User information updated successfully."

    @staticmethod
    def _admin_count(conn):
        row = db_manager.fetch_one(conn, "SELECT COUNT(*) AS value FROM user WHERE IsAdmin = 1")
        return int(row["value"]) if row else 0

    def delete_user(self, student_id):
        sid = str(student_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                user = db_manager.fetch_one(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError("User not found.")
                loans = db_manager.fetch_one(
                    conn,
                    "SELECT COUNT(*) AS value FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )["value"]
                if loans:
                    raise BusinessError(f"Cannot delete: the user still has {loans} unreturned book(s).")
                if user["IsAdmin"] and self._admin_count(conn) <= 1:
                    raise BusinessError("Cannot delete the last administrator.")
                reservations = db_manager.fetch_all(
                    conn,
                    "SELECT BookId, BookingState FROM user_book "
                    "WHERE StudentId = ? AND BookingState > 0 AND BorrowState = 0",
                    (sid,),
                )
                for res in reservations:
                    conn.execute(
                        "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?",
                        (res["BookId"],),
                    )
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BookingState > ?",
                        (res["BookId"], res["BookingState"]),
                    )
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Delete failed due to a database error."
        log_operation("USER_DELETE", sid, "user deleted")
        return True, f"User '{sid}' has been deleted."

    def set_privilege(self, student_id, is_admin):
        """Grant (True) or revoke (False) administrator privileges."""
        sid = str(student_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                user = db_manager.fetch_one(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError("User not found.")
                if not is_admin and user["IsAdmin"] and self._admin_count(conn) <= 1:
                    raise BusinessError("Cannot remove the last administrator.")
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, sid),
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Privilege update failed due to a database error."
        role = "administrator" if is_admin else "regular user"
        log_operation("PRIVILEGE", sid, f"role set to {role}")
        return True, f"User '{sid}' is now a {role}."

    # ----- import / export --------------------------------------------------
    def export_users(self, path):
        """Export user data (never password hashes). CSV by default, JSON for .json paths."""
        records = [
            {
                "StudentId": user.student_id,
                "Name": user.name,
                "IsAdmin": user.is_admin,
                "tel": user.tel or "",
                "CreateTime": user.create_time or "",
            }
            for user in self.get_all_users()
        ]
        fields = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
        if file_exchange.write_records(path, records, fields):
            log_operation("EXPORT_USERS", "admin", f"{len(records)} users exported to {path}")
            return True, f"Exported {len(records)} user(s) to {path}."
        return False, "Export failed. See the messages above."

    def import_users(self, path):
        """Import users from a JSON or CSV file. Existing IDs are skipped."""
        raw_records = file_exchange.read_records(path)
        if raw_records is None:
            return False, "Import failed: the file could not be read."
        imported = skipped = 0
        errors = []
        for index, raw in enumerate(raw_records, 1):
            record = normalize_record(raw)
            sid = pick(record, "studentid")
            name = pick(record, "name")
            password = pick(record, "password") or DEFAULT_IMPORT_PASSWORD
            tel = pick(record, "tel", "contact") or None
            is_admin = pick(record, "isadmin").lower() in ("1", "true", "yes")
            ok, message = self._validate_fields(sid, name, password, tel)
            if not ok:
                errors.append(f"row {index}: {message}")
                continue
            if self.get_user_by_id(sid) is not None:
                skipped += 1
                continue
            try:
                self._insert_user(sid, name, password, tel, is_admin)
                imported += 1
            except DatabaseError:
                errors.append(f"row {index}: database error for '{sid}'")
        for line in errors[:5]:
            print(f"  Skipped {line}")
        if errors:
            log_error("IMPORT_USERS", f"{len(errors)} rows failed in {path}")
        log_operation("IMPORT_USERS", "admin", f"{path}: {imported} imported")
        return True, (f"Import finished: {imported} imported, {skipped} skipped "
                      f"(already exist), {len(errors)} failed.")


user_service = UserService()
